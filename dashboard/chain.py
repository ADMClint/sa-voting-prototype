# dashboard/chain.py
# Reads the voting contract on the blockchain: every VoteCast and RevoteOpened record, plus a few live values.
# The dashboard shows nothing that does not come from these public records.
import threading
import time

import requests
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

CONTRACT_ABI = [
    {"type": "function", "name": "electionOpen", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "bool"}]},
    {"type": "function", "name": "totalBallots", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "uint256"}]},
    {"type": "function", "name": "partyCount", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "uint8"}]},
    {"type": "function", "name": "electionName", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "string"}]},
]

VOTE_CAST_SIG = "VoteCast(bytes32,uint8,uint8,uint16,uint8,uint8,uint64)"
REVOTE_SIG = "RevoteOpened(uint8,uint16,uint8,bytes32)"
START_CHUNK = 2000
RECENT_OVERLAP = 600          # blocks re-read from the live connection after a history backfill (duplicates are ignored)
DEFAULT_HISTORY_URL = "https://eth-sepolia.blockscout.com"


def is_pruned(exc):
    """True when a node says it has deleted the old records we asked for (e.g. error 4444)."""
    text = str(exc).lower()
    return "pruned" in text or "4444" in text or "history" in text and "unavailable" in text


def fetch_history(base_url, address, from_block, vote_topic, revote_topic, max_pages=400):
    """
    Reads old VoteCast / RevoteOpened records from a block explorer's open API (Blockscout), which keeps full
    history. Returns raw logs in the same shape the blockchain node gives, oldest first.
    """
    url = f"{base_url.rstrip('/')}/api/v2/addresses/{address}/logs"
    params, found = {}, []
    for _ in range(max_pages):
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()
        body = response.json()
        stop = False
        for item in body.get("items", []):
            if item["block_number"] < from_block:
                stop = True
                continue
            topics = [t for t in (item.get("topics") or []) if t]
            if not topics or topics[0].lower() not in (vote_topic.lower(), revote_topic.lower()):
                continue
            found.append({"blockNumber": item["block_number"], "index": item.get("index", 0),
                          "transactionHash": bytes.fromhex(item["transaction_hash"][2:]),
                          "topics": [bytes.fromhex(t[2:]) for t in topics],
                          "data": bytes.fromhex((item.get("data") or "0x")[2:])})
        nxt = body.get("next_page_params")
        if stop or not nxt:
            break
        params = nxt
    found.sort(key=lambda l: (l["blockNumber"], l["index"]))
    return found


def _word(data, index):
    return int.from_bytes(bytes(data)[index * 32:(index + 1) * 32], "big")


def decode_log(log, vote_topic, revote_topic):
    """
    Turns one raw log into a plain dict. Returns ("vote", dict), ("revote", dict) or (None, None).
      VoteCast:     topics = [sig, token, ballot]   data = provinceId, municipalityId, round, choice, timestamp
      RevoteOpened: topics = [sig, ballot, municipalityId]   data = newRound, reasonHash
    """
    topics = [bytes(t) for t in log["topics"]]
    first = Web3.to_hex(topics[0])
    if first == vote_topic:
        return "vote", {
            "block": log["blockNumber"], "tx": Web3.to_hex(log["transactionHash"]), "token": Web3.to_hex(topics[1]),
            "ballot": int.from_bytes(topics[2], "big"), "province": _word(log["data"], 0), "muni": _word(log["data"], 1),
            "round": _word(log["data"], 2), "choice": _word(log["data"], 3), "ts": _word(log["data"], 4),
        }
    if first == revote_topic:
        return "revote", {
            "block": log["blockNumber"], "ballot": int.from_bytes(topics[1], "big"),
            "muni": int.from_bytes(topics[2], "big"), "new_round": _word(log["data"], 0),
        }
    return None, None


class VoteLedger:
    """Reads and caches the contract's records. One shared copy serves every visitor."""

    def __init__(self, rpc_url, contract_address, start_block, history_url=DEFAULT_HISTORY_URL):
        # RPC_URL may list several connections separated by commas. If one refuses (for example "pruned
        # history unavailable"), the reader switches to the next one by itself.
        self.urls = [u.strip() for u in str(rpc_url).split(",") if u.strip()]
        self.url_index = 0
        self.address = Web3.to_checksum_address(contract_address)
        self.vote_topic = Web3.to_hex(Web3.keccak(text=VOTE_CAST_SIG))
        self.revote_topic = Web3.to_hex(Web3.keccak(text=REVOTE_SIG))
        self.next_block = start_block
        self.chunk = START_CHUNK
        self.events = []
        self.revotes = []
        self.lock = threading.Lock()
        self.history_url = (history_url or "").strip()
        self.backfilled = False
        self._backfill_tried = 0.0
        self.gap = None           # (first_missing_block, first_readable_block) if the node has deleted old records
        self._seen = set()
        self._connect()

    def _connect(self):
        self.w3 = Web3(Web3.HTTPProvider(self.urls[self.url_index], request_kwargs={"timeout": 25}))
        self.w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)  # harmless on Sepolia
        self.contract = self.w3.eth.contract(address=self.address, abi=CONTRACT_ABI)

    def _switch_connection(self):
        if len(self.urls) < 2:
            return False
        self.url_index = (self.url_index + 1) % len(self.urls)
        self._connect()
        return True

    def _add(self, log):
        """Decodes one raw log and stores it unless it was already stored."""
        kind, record = decode_log(log, self.vote_topic, self.revote_topic)
        if kind == "vote":
            key = ("v", record["tx"], record["token"], record["ballot"])
            if key not in self._seen:
                self._seen.add(key)
                self.events.append(record)
        elif kind == "revote":
            key = ("r", record["block"], record["ballot"], record["muni"], record["new_round"])
            if key not in self._seen:
                self._seen.add(key)
                self.revotes.append(record)

    def _backfill(self, latest):
        """One-off: load the full history from the block explorer, then let the live connection take over."""
        if self.backfilled or not self.history_url or time.time() - self._backfill_tried < 60:
            return
        self._backfill_tried = time.time()
        try:
            logs = fetch_history(self.history_url, self.address, self.next_block, self.vote_topic, self.revote_topic)
        except Exception:
            return                                  # the live connection is still tried below
        for log in logs:
            self._add(log)
        self.next_block = max(self.next_block, latest - RECENT_OVERLAP)
        self.backfilled = True
        self.gap = None

    def _first_readable_block(self, low, high):
        """Binary search for the oldest block this node will still answer for."""
        def readable(block):
            try:
                self.w3.eth.get_logs({"address": self.address, "fromBlock": block, "toBlock": block})
                return True
            except Exception:
                return False
        if not readable(high):
            raise RuntimeError("The blockchain connection cannot read even the newest blocks.")
        while low < high:
            mid = (low + high) // 2
            if readable(mid):
                high = mid
            else:
                low = mid + 1
        return low

    def sync(self):
        """
        Reads any blocks not read yet. Order of attempts: (1) the explorer's full history once, (2) the live
        connection in chunks, halving the chunk size if refused, (3) the next listed connection, (4) if the node
        has deleted old records, skip to what it still has and record the gap so the page can say so.
        """
        with self.lock:
            latest = self.w3.eth.block_number
            self._backfill(latest)
            switches = 0
            while self.next_block <= latest:
                end = min(self.next_block + self.chunk - 1, latest)
                try:
                    logs = self.w3.eth.get_logs({"address": self.address, "fromBlock": self.next_block, "toBlock": end,
                                                 "topics": [[self.vote_topic, self.revote_topic]]})
                except Exception as exc:
                    if is_pruned(exc):
                        if switches < len(self.urls) - 1 and self._switch_connection():
                            switches += 1
                            continue
                        first = self._first_readable_block(self.next_block, latest)
                        if first > self.next_block:
                            self.gap = (self.next_block, first)
                            self.next_block = first
                        continue
                    if self.chunk > 100:
                        self.chunk = max(100, self.chunk // 2)
                        continue
                    if switches < len(self.urls) - 1 and self._switch_connection():
                        switches += 1
                        self.chunk = START_CHUNK
                        continue
                    raise
                switches = 0
                for log in logs:
                    self._add(log)
                self.next_block = end + 1
            return latest

    def live_values(self):
        c = self.contract.functions
        return {"open": bool(c.electionOpen().call()), "total": int(c.totalBallots().call()),
                "parties": int(c.partyCount().call()), "name": str(c.electionName().call())}

    def average_block_time(self, latest, sample=50):
        older = max(latest - sample, 0)
        if latest == older:
            return 0.0
        newest, old = self.w3.eth.get_block(latest), self.w3.eth.get_block(older)
        return (newest["timestamp"] - old["timestamp"]) / (latest - older)
