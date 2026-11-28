// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title SAVotingV2 - ballot box for national and provincial elections (PROTOTYPE)
/// @notice One voter casts a provincial ballot and a national ballot together. Each ballot records
///         the voter's municipality (never the voter) and one choice:
///           0 .. partyCount-1  a party        254  spoilt ballot        255  "no vote" in protest
///         Protest and spoilt ballots are recorded and shown, but they are NOT party votes.
/// @dev Compile with Solidity 0.8.24, EVM version "paris", optimizer ON (200 runs).
///
///      WHY THIS CONTRACT IS SO SMALL: since Sepolia's Glamsterdam upgrade (6 October 2026), every
///      new byte of contract code and every new storage slot costs far more gas. So this contract
///      stores almost nothing. Every vote is written as an event (VoteCast), which is permanent,
///      public and cheap, and the dashboard rebuilds all tallies, maps and tables from those events.
///      Tokens are checked off-chain by the relay (blind signatures); this contract only stops a
///      token from being used twice. Free-text comments are NEVER stored here.
contract SAVotingV2 {
    // ------------------------------------------------------------------ errors
    error NotOwner();
    error NotRelayer();
    error ElectionNotOpen();
    error InvalidConfiguration();
    error InvalidBallot();
    error InvalidArea();
    error InvalidChoice();
    error InvalidToken();
    error TokenAlreadyUsed();
    error EmptyBatch();
    error TooManyRounds();

    // ------------------------------------------------------------------ events
    /// @dev The dashboard rebuilds every map and table from these logs.
    event VoteCast(
        bytes32 indexed token,
        uint8 indexed ballot,
        uint8 provinceId,
        uint16 municipalityId,
        uint8 round,
        uint8 choice,
        uint64 timestamp
    );
    event RevoteOpened(uint8 indexed ballot, uint16 indexed municipalityId, uint8 newRound, bytes32 reasonHash);
    event PartyCountChanged(uint8 newPartyCount);
    event RelayerChanged(address indexed newRelayer);
    event ElectionClosed(uint256 totalBallots);

    // ------------------------------------------------------------------ constants
    uint8 public constant BALLOT_PROVINCIAL = 0;
    uint8 public constant BALLOT_NATIONAL = 1;
    uint8 public constant CHOICE_SPOIL = 254;
    uint8 public constant CHOICE_NO_VOTE = 255;
    uint8 public constant MAX_PARTIES = 64;
    uint8 public constant PROVINCES = 9;

    string public constant electionName = "SA Test Election 2026 - National and Provincial";
    uint16 public constant municipalityCount = 213;

    /// @dev One byte per municipality (in municipality id order): the id of its province.
    ///      0 Eastern Cape, 1 Free State, 2 Gauteng, 3 KwaZulu-Natal, 4 Limpopo,
    ///      5 Mpumalanga, 6 North West, 7 Northern Cape, 8 Western Cape.
    bytes private constant PROVINCE_TABLE = hex"000000000000000000000000000000000000000000000000000000000000000000010101010101010101010101010101010101010202020202020202020303030303030303030303030303030303030303030303030303030303030303030303030303030303030303040404040404040404040404040404040404040404040505050505050505050505050505050505060606060606060606060606060606060606070707070707070707070707070707070707070707070707070708080808080808080808080808080808080808080808080808";

    // ------------------------------------------------------------------ types
    struct Vote {
        bytes32 token;
        uint8 ballot;
        uint16 municipalityId;
        uint8 choice;
    }

    // ------------------------------------------------------------------ storage
    address public immutable owner;

    // these three share one storage slot
    address public relayer;
    bool public electionOpen;
    uint8 public partyCount;

    uint256 public totalBallots; // every ballot ever cast, including ones later set aside by a re-vote

    mapping(bytes32 => bool) public tokenUsed;

    // A re-vote adds 1 to an area's round. Earlier rounds stay on record (in the logs) but stop counting.
    mapping(uint8 => mapping(uint16 => uint8)) private roundOffset; // [ballot][municipality]

    // ------------------------------------------------------------------ modifiers
    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    /// @dev Only the relay may submit votes: the token travels in the calldata, so if anyone could
    ///      call castVotes, someone watching the public mempool could use a token before its voter.
    modifier onlyRelayer() {
        if (msg.sender != relayer) revert NotRelayer();
        _;
    }

    // ------------------------------------------------------------------ constructor
    /// @param _relayer     Wallet used by the Edge Function to submit votes.
    /// @param _partyCount  Parties on the ballot now (15). It can be raised later, up to 64.
    constructor(address _relayer, uint8 _partyCount) {
        if (_relayer == address(0) || _partyCount < 2 || _partyCount > MAX_PARTIES) revert InvalidConfiguration();
        owner = msg.sender;
        relayer = _relayer;
        partyCount = _partyCount;
        electionOpen = true;
    }

    // ------------------------------------------------------------------ admin
    /// @notice Add parties without redeploying. Party numbers never change meaning.
    function setPartyCount(uint8 newCount) external onlyOwner {
        if (newCount < partyCount || newCount > MAX_PARTIES) revert InvalidConfiguration();
        partyCount = newCount;
        emit PartyCountChanged(newCount);
    }

    function setRelayer(address newRelayer) external onlyOwner {
        if (newRelayer == address(0)) revert InvalidConfiguration();
        relayer = newRelayer;
        emit RelayerChanged(newRelayer);
    }

    function closeElection() external onlyOwner {
        if (!electionOpen) revert ElectionNotOpen();
        electionOpen = false;
        emit ElectionClosed(totalBallots);
    }

    /// @notice Starts a new voting round for one ballot in one municipality (an official re-vote).
    ///         Votes from earlier rounds stay on the public record but are no longer counted.
    /// @param reasonHash A hash of the official decision (for example the IEC or Electoral Court order).
    function openRevote(uint8 ballot, uint16 municipalityId, bytes32 reasonHash) external onlyOwner {
        if (ballot > BALLOT_NATIONAL) revert InvalidBallot();
        provinceOf(municipalityId); // reverts if the municipality does not exist
        uint8 offset = roundOffset[ballot][municipalityId];
        if (offset >= 250) revert TooManyRounds();
        roundOffset[ballot][municipalityId] = offset + 1;
        emit RevoteOpened(ballot, municipalityId, offset + 2, reasonHash);
    }

    // ------------------------------------------------------------------ voting
    /// @notice Records the voter's ballots in one all-or-nothing transaction.
    function castVotes(Vote[] calldata votes) external onlyRelayer {
        if (!electionOpen) revert ElectionNotOpen();
        uint256 count = votes.length;
        if (count == 0) revert EmptyBatch();
        for (uint256 i = 0; i < count; ++i) {
            _cast(votes[i]);
        }
    }

    function _cast(Vote calldata v) private {
        if (v.ballot > BALLOT_NATIONAL) revert InvalidBallot();
        uint8 provinceId = provinceOf(v.municipalityId); // also checks the municipality exists
        if (!(v.choice < partyCount || v.choice == CHOICE_SPOIL || v.choice == CHOICE_NO_VOTE)) revert InvalidChoice();
        if (v.token == bytes32(0)) revert InvalidToken();
        if (tokenUsed[v.token]) revert TokenAlreadyUsed();
        tokenUsed[v.token] = true;
        totalBallots += 1;

        uint8 round = roundOffset[v.ballot][v.municipalityId] + 1;
        emit VoteCast(v.token, v.ballot, provinceId, v.municipalityId, round, v.choice, uint64(block.timestamp));
    }

    // ------------------------------------------------------------------ views
    /// @notice The round an area is currently voting in (1 unless a re-vote was opened).
    function currentRound(uint8 ballot, uint16 municipalityId) external view returns (uint8) {
        return roundOffset[ballot][municipalityId] + 1;
    }

    /// @notice The province (0 to 8) a municipality belongs to.
    function provinceOf(uint16 municipalityId) public pure returns (uint8) {
        bytes memory table = PROVINCE_TABLE;
        if (municipalityId >= table.length) revert InvalidArea();
        return uint8(table[municipalityId]);
    }
}
