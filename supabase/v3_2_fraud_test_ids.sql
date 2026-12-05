-- v3 STEP 2 of 2. Adds 50 FICTIONAL test people who must be refused at the polling station:
--   25 marked DECEASED and 25 marked FOREIGN NATIONAL on the (mock) voters' roll, spread over all 9 provinces.
-- Run this AFTER v3_1_install.sql. Safe to run twice (existing ids are skipped).
-- The same list is in fraud_test_ids.csv so you can open it in Excel and copy the ID numbers to test with.
-- Every ID passes the normal ID checks, so the app treats it as a real attempt and the fraud rule catches it.

insert into public.mock_registry (id_number, full_name, province, municipality, voter_status) values
  ('8207203222081', 'Themba Smit', 'Eastern Cape', 'BUF - Buffalo City', 'deceased'),
  ('4209275620089', 'Gugu Baloyi', 'Free State', 'FS183 - Tswelopele', 'deceased'),
  ('4509013203084', 'Ayesha Van Wyk', 'Gauteng', 'GT481 - Mogale City', 'deceased'),
  ('5702027283080', 'Nomsa Van Wyk', 'KwaZulu-Natal', 'KZN238 - Alfred Duma', 'deceased'),
  ('7204228122082', 'Sipho Mthembu', 'Limpopo', 'LIM367 - Mogalakwena', 'deceased'),
  ('4110192665084', 'Tshepo Baloyi', 'Mpumalanga', 'MP321 - Thaba Chweu', 'deceased'),
  ('7511256991083', 'Sipho Naidoo', 'North West', 'NW404 - Maquassi Hills', 'deceased'),
  ('6707020930081', 'Dumisani Venter', 'Northern Cape', 'NC076 - THEMBELIHLE', 'deceased'),
  ('8010123581085', 'Refilwe Maseko', 'Western Cape', 'WC013 - Bergrivier', 'deceased'),
  ('6404283812087', 'Pieter Cele', 'Eastern Cape', 'EC137 - Dr. A.B. Xuma', 'deceased'),
  ('4802196286087', 'Anele Van Wyk', 'Free State', 'FS203 - Ngwathe', 'deceased'),
  ('4910017297082', 'Kagiso Van Wyk', 'Gauteng', 'GT485 - Rand West City', 'deceased'),
  ('4101225730086', 'Tshepo Ndlovu', 'KwaZulu-Natal', 'KZN245 - uMvoti', 'deceased'),
  ('6909068422084', 'Ruan Mahlangu', 'Limpopo', 'LIM472 - Elias Motsoaledi', 'deceased'),
  ('5107238791089', 'Thabo Naidoo', 'Mpumalanga', 'MP311 - Victor Khanye', 'deceased'),
  ('4604281316088', 'Johan Ndlovu', 'North West', 'NW374 - Kgetlengrivier', 'deceased'),
  ('6205267572088', 'Sipho Tshabalala', 'Northern Cape', 'NC077 - SIYATHEMBA', 'deceased'),
  ('7704140007089', 'Lerato Ndlovu', 'Western Cape', 'WC025 - Breede Valley', 'deceased'),
  ('8509209045089', 'Zanele Tshabalala', 'Eastern Cape', 'EC105 - Ndlambe', 'deceased'),
  ('6506046974085', 'Themba Mokoena', 'Free State', 'FS203 - Ngwathe', 'deceased'),
  ('5708032647086', 'Yusuf Nkosi', 'Gauteng', 'GT484 - Merafong City', 'deceased'),
  ('8004021137082', 'Refilwe Cele', 'KwaZulu-Natal', 'KZN254 - Dannhauser', 'deceased'),
  ('6609183177080', 'Lwazi Ndlovu', 'Limpopo', 'LIM331 - Greater Giyani', 'deceased'),
  ('7409135106082', 'Gugu Mahlangu', 'Mpumalanga', 'MP324 - Nkomazi', 'deceased'),
  ('6312080926085', 'Dumisani Mthembu', 'North West', 'NW371 - Moretele', 'deceased'),
  ('9203108957185', 'Hendrik Mthembu', 'Northern Cape', 'NC078 - SIYANCUMA', 'foreign_national'),
  ('7101026010180', 'Thabo Venter', 'Western Cape', 'WC047 - Bitou', 'foreign_national'),
  ('8609191550185', 'Fatima Sithole', 'Eastern Cape', 'EC138 - Sakhisizwe', 'foreign_national'),
  ('9711207185185', 'Ayesha Baloyi', 'Free State', 'FS196 - Mantsopa', 'foreign_national'),
  ('9508088326189', 'Gugu Maseko', 'Gauteng', 'GT481 - Mogale City', 'foreign_national'),
  ('8502184224183', 'Tshepo Radebe', 'KwaZulu-Natal', 'KZN235 - Okhahlamba', 'foreign_national'),
  ('6708288462189', 'Fatima Tshabalala', 'Limpopo', 'LIM332 - Greater Letaba', 'foreign_national'),
  ('7107188906180', 'Chantal Van Wyk', 'Mpumalanga', 'MP301 - Chief Albert Luthuli', 'foreign_national'),
  ('9603146339181', 'Busisiwe Naidoo', 'North West', 'NW373 - Rustenburg', 'foreign_national'),
  ('8904074910188', 'Dumisani Mokoena', 'Northern Cape', 'NC076 - THEMBELIHLE', 'foreign_national'),
  ('8504022569183', 'Fatima Adams', 'Western Cape', 'WC044 - George', 'foreign_national'),
  ('8006168013182', 'Zanele Adams', 'Eastern Cape', 'EC444 - Ntabankulu', 'foreign_national'),
  ('7506022257181', 'Naledi Van Wyk', 'Free State', 'FS203 - Ngwathe', 'foreign_national'),
  ('7107209000187', 'Sipho Mokoena', 'Gauteng', 'GT421 - Emfuleni', 'foreign_national'),
  ('9711018535180', 'Tshepo Venter', 'KwaZulu-Natal', 'KZN266 - Ulundi', 'foreign_national'),
  ('8909077972184', 'Fatima Radebe', 'Limpopo', 'LIM334 - Ba-Phalaborwa', 'foreign_national'),
  ('8604097735188', 'Thabo Cele', 'Mpumalanga', 'MP312 - Emalahleni', 'foreign_national'),
  ('6505091454183', 'Themba Ndlovu', 'North West', 'NW385 - Ramotshere Moiloa', 'foreign_national'),
  ('8908097392183', 'Anele Baloyi', 'Northern Cape', 'NC451 - Joe Morolong', 'foreign_national'),
  ('6502105708183', 'Hendrik Naidoo', 'Western Cape', 'WC024 - Stellenbosch', 'foreign_national'),
  ('9309279816181', 'Fatima Molefe', 'Eastern Cape', 'EC137 - Dr. A.B. Xuma', 'foreign_national'),
  ('8906171670185', 'Fatima Maseko', 'Free State', 'FS185 - Nala', 'foreign_national'),
  ('7806220850187', 'Busisiwe Pretorius', 'Gauteng', 'GT421 - Emfuleni', 'foreign_national'),
  ('8304156506188', 'Yusuf Mahlangu', 'KwaZulu-Natal', 'KZN265 - Nongoma', 'foreign_national'),
  ('8007072585182', 'Zanele Khumalo', 'Limpopo', 'LIM368 - Modimolle-Mookgophong', 'foreign_national')
on conflict (id_number) do nothing;

-- Check: should show 25 and 25
select voter_status, count(*) from public.mock_registry where voter_status <> 'active' group by voter_status;
