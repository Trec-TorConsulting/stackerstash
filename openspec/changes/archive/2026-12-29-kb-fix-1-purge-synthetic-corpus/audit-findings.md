# Audit findings for the corpus purge

Reference material for `kb-fix-1-purge-synthetic-corpus`. These findings come from a sample review on December 29, 2026. `CMC` is `data/corpus/coin_master_catalog.csv`. Line numbers refer to commit `0ab3c3c`, so locate records by identity. Confirm each correction against its source before publishing it. Review sites are evidence for checking and are not ingestion sources.

## Confirmed sample

| Fact | Recorded | Published | Source |
|---|---|---|---|
| 1894-S Barber dime mintage | 10,023,000 | 24 | [NGC](https://www.ngccoin.com/redirects/coin-explorer/14805/) |
| 1916 Standing Liberty quarter shown | 3,988,800 | 52,000 | [NGC](https://www.ngccoin.com/redirects/coin-explorer/15704/) |
| 1949-S dime mintage | 1,351 | 13,510,000 | [NGC](https://www.ngccoin.com/redirects/coin-explorer/15093/) |
| 1850-CC double eagle | Exists | Carson City struck 1870-1893 | [US Mint](https://www.usmint.gov/learn/collecting-basics/mint-marks) |
| 1859 Indian cent | 3.11 g bronze | 4.67 g copper-nickel | [NGC](https://www.ngccoin.com/redirects/coin-explorer/12057/) |
| 1887 Donkey Tail | VAM-1A and 1B | VAM-25A | [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77561/) |
| 1983 doubled die reverse cent | FS-101 (one row) | FS-801 | [Variety Vista](http://varietyvista.com/01b%20LC%20Doubled%20Dies%20Vol%202/DDR%201983.htm) |
| Silver Philharmonic | 1.5 oz, 46.655 g | 1 oz, 1.50 euro face | [Wikipedia](https://en.wikipedia.org/wiki/Vienna_Philharmonic_(coin)) |
| Canadian dime | 23.33 g | 2.33 g | [Wikipedia](https://en.wikipedia.org/wiki/Dime_(Canadian_coin)) |
| 1921 Walker mint mark | Obverse | Reverse | [Wikipedia](https://en.wikipedia.org/wiki/Walking_Liberty_half_dollar) |
| Silver Eagle ping | 4,680 Hz | About 3,740 Hz | [Pingcoin](https://pingcoin.com/coin-frequencies) |
| Serial prefix M | 2017A | 2013 | [BEP](https://www.bep.gov/currency/serial-numbers/) |
| 1899 Black Eagle, Lyons-Roberts | Fr. 237 | Fr. 226 | [GreatCollections](https://www.greatcollections.com/Coin/2278657/Fr-226-1899-1-Silver-Certificate-Note-Note-Lyons-Roberts-PMG-Superb-Gem-Unc-67-EPQ) |
| Alpha Timetwister | #268 | #84 | [Scryfall](https://scryfall.com/card/lea/84/timetwister) |
| Celebrini Young Guns | #201 | #451 | [Checklist Insider](https://www.checklistinsider.com/2024-25-upper-deck-series-2-hockey) |
| PSA 9 front centering | 65/35 | 60/40, with discretionary leeway | [PSA](https://www.psacard.com/gradingstandards) |

## US coins

### Wrong: mintage
| Where | Ours | Source |
|---|---|---|
| CMC L4142, 1949-S dime | 1,351 | 13,510,000 https://www.ngccoin.com/redirects/coin-explorer/15093/ |
| CMC L252, 1894-S dime | 10,023,000 | 24 https://www.ngccoin.com/redirects/coin-explorer/14805/ |
| CMC L253, 1894-S survival | 3 | 9 confirmed (same URL) |
| CMC L2420, 1877 cent | 68,600,000 | 852,500 https://www.ngccoin.com/redirects/coin-explorer/12127/ |
| CMC L4735, 1885 Trade | 1,706,599 | 5 https://www.ngccoin.com/redirects/coin-explorer/17065/ |
| CMC L4746, 1873 2-cent | 3,433,500 | About 1,100 proofs https://www.ngccoin.com/redirects/coin-explorer/13651/ and /13654/ |
| CMC L4749, 1921 Walker | "Lowest mintage" | 1921-D is lowest https://www.ngccoin.com/redirects/coin-explorer/16584/ |
| CMC L4545, 1870-S dollar | 12 struck, 1 survives | Unreported; 9 confirmed https://www.ngccoin.com/redirects/coin-explorer/16965/ |
| `us_jefferson_nickels` 1938-D / 1939-S | 5,340,000 / 6,527,000 | 5,376,000 / 6,630,000 https://www.ngccoin.com/redirects/coin-explorer/14001/ and /14006/ |
| CMC L415, 1892-S half | 1,160,000 | 1,029,028 https://en.wikipedia.org/wiki/United_States_half_dollar_mintage_figures |
| CMC L416, 1897-S half | 933,000 | 933,900 https://www.ngccoin.com/redirects/coin-explorer/16479/ |
| CMC L3228, 1995 cent | 641,421,000, KEY_DATE | 6,411,440,000 https://en.wikipedia.org/wiki/Lincoln_cent_mintage_figures |
| `us_lincoln_mem_1970_s` | 350,280,000 | 690,560,004 (same URL) |
| CMC L4509/L4507, 2021 P/D dime | 1,425.75M / 1,397.25M | 1,349.25M / 1,481M https://www.coinnews.net/2022/01/21/u-s-mint-produced-nearly-14-5-billion-coins-for-circulation-in-2021/ |
| CMC L3218/L3217, 2022 P/D cent | 3,199.2M / 3,160M | 3,129.2M / 3,230.4M https://www.coinnews.net/2023/01/25/u-s-mint-produced-13-6-billion-coins-circulation-2022/ |
| CMC L3025, 2023-P half | 26.8M | 30.2M https://www.coinnews.net/2024/01/19/u-s-mint-produces-11-38-billion-coins-for-circulation-in-2023-lowest-since-2012/ |
| CMC L2791/L2789, 2024 P/D nickel | 112M / 104M | 79.92M / 32.88M https://www.coinnews.net/2025/01/14/u-s-mint-coin-production-in-2024-lowest-level-since-great-recession/ |
| CMC L3222/L3221, 2024 P/D cent; L3026 half | 1,600M / 1,622M; 18M | 1,712M / 1,513.2M; 15.7M (same URL) |
| CMC L3223, 2025-D cent | 1.4B | 645.2M https://www.coinnews.net/2026/01/26/us-mint-coin-production-2025/ |
| CMC L4549/L4548, Mayflower P/D | 180M / 175M | 146.4M / 170.2M through Nov https://www.coinnews.net/2026/12/14/coin-production-dimes-top-1-billion/ |
| CMC L1467, 2026-P dime | 220M | 532.5M through Nov (same URL) |
| CMC L107, 2026-W ASE | 8,500,000 | W-marked: 500,000 proof + 125,000 enhanced limits. Unmarked bullion: 12,355,500 through Nov. https://www.usmint.gov/american-eagle-2026-one-ounce-silver-proof-coin-26EA.html and `…enhanced-uncirculated-coin-26EG.html` |
| CMC L102, 2022 ASE | 15,963,500 | 16,000,000 https://www.usmint.gov/about/production-sales-figures/bullion-sales |

Of the 18 hand-entered 2021–2024 clad rows I compared, only the 2021-P half (5.4M) matched.

### Wrong: existence, mint, and specs
| Where | Ours | Source |
|---|---|---|
| CMC L563, L570, L572, L583, L585 | P | S only https://www.ngccoin.com/price-guide/united-states/commemoratives/71/ |
| CMC L611, L1750, L325 | 1850-CC, 1880-C, 1915-O | CC 1870–93, C 1838–61, O to 1909 https://www.usmint.gov/learn/collecting-basics/mint-marks |
| CMC L196, 2009-W ASE | 4,976,500 | No W-marked issue https://www.ngccoin.com/price-guide/united-states/american-eagles-and-bullion-coins/76/ |
| `us_jefferson_1942_d` | 35% silver | Copper-nickel https://www.ngccoin.com/redirects/coin-explorer/14014/ |
| `us_jefferson_1950_s` | Exists | No such coin https://www.ngccoin.com/price-guide/united-states/nickels/25/ |
| `us_indian_1859` | 3.11 g bronze | 4.67 g copper-nickel https://www.ngccoin.com/redirects/coin-explorer/12057/ |
| `us_lincoln_2009_*_s` | 2.5 g zinc | 3.11 g bronze https://www.ngccoin.com/redirects/coin-explorer/822215/ |
| `us_lincoln_shield_2017`, `us_sba_1979` | No mint mark | P https://www.usmint.gov/learn/collecting-basics/mint-marks |
| `us_seated_half_dime_type` | 2.5 g | 1.24 g https://www.ngccoin.com/redirects/coin-explorer/14377/ |
| `us_ike_1975*`, `us_ike_1978_s` | Exists; 40% silver | No 1975 date; clad https://www.ngccoin.com/redirects/coin-explorer/17438/ |
| `us_sac_*`, `us_pres_*` | Reeded copper-nickel | Manganese-brass, plain or lettered https://www.ngccoin.com/redirects/coin-explorer/824013/ and /20853/ |
| `us_pres_2016_carter_*` | Carter; no 2020 Bush | Reagan in 2016; Bush in 2020 https://www.ngccoin.com/price-guide/united-states/dollars/89/ |
| `us_atb_2021_*` | 5 designs | 1 https://www.ngccoin.com/price-guide/united-states/quarters/103/ |
| `us_gold_10_eagle_1800` | 16.718 g, .900 | 17.5 g, .916 https://www.ngccoin.com/redirects/coin-explorer/18563/ |
| `us_gold_20_saint_1924` | Reeded | Lettered https://www.ngccoin.com/redirects/coin-explorer/19177/ |
| `us_series_master` L72 | 1856-D is Type 2 | Type 3; only 1856-S is Type 2 https://en.wikipedia.org/wiki/Gold_dollar |
| `modern_bullion` L11 | $5 gold from 1984; .9999 from 2019 | 1984 was $10, $5 began 1986; still 90% gold in 2026 https://www.ngccoin.com/redirects/coin-explorer/619614/ and https://www.coinnews.net/2026/12/22/2026-world-cup-coins-could-set-new-mintage-lows/ |
| CMC L2490 | 1938-D/S Jefferson | That overmintmark is a Buffalo nickel https://en.wikipedia.org/wiki/Buffalo_nickel |
| `authentication.py` L91 | AW monogram on reverse | On the obverse https://www.usmint.gov/american-eagle-2026-one-ounce-silver-proof-coin-26EA.html |

**Internal conflicts:** Mercury thickness is 1.1 mm in the series file and 1.35 in metallurgy. Morgan tolerance is 0.4 g vs 0.259 g in `acoustic_ping_profiles.json`. Morgan set size is 97 vs 96. `US-1D-ASE-8626` lists an "O" mint. `us_const_40_kennedy` and `us_const_35_war` carry 2.5 g / 90% specs.

## Varieties and rules

B is the baseline batch, U6 came from `expand_corpus_uplifts.py`, D10 from `expand_domain_10_corpus.py`.


**Wrong: VAM**
8. 1887 VAM-2 (B): ours "Alligator Eye", source 1887/6 overdate. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77570/)
9. 1887 VAM-12 (B): ours "87/86 Overdate", source Gator Eye. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77586/)
10. 1887 Donkey Tail: ours VAM-1A (U6) and VAM-1B (B), source VAM-25A. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77561/)
11. 1888-O VAM-4 (D10): ours "Spitting Eagle", source Hot Lips. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77671/)
12. 1880-CC VAM-5 (U6): ours "Low 7", source High 7. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77271/)
13. 1878 VAM-14.11 (U6): ours "7/8 Tail Feathers", source 8TF Eye Spikes. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77011/)
14. 1878-S VAM-6 (U6): ours "Long Nock", source DDO "Rib". [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77133/)
15. 1924 VAM-1A (B, U6): ours "Wing Break", source Bar D. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/peace-dollars-1921-1935/217620/)
16. 1922 Moustache (U6): ours VAM-1F, source VAM-12A. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/peace-dollars-1921-1935/77428/)
17. `varieties_major.json` gives the VAM code "8TF" for the 1878 8TF. That is a type name, and 8TF VAMs are numbered like VAM-14.11. [NGC](https://www.ngccoin.com/variety-plus/united-states/dollars/morgan-dollars-1878-1921/77011/)

**Wrong: FS and RPM**
18. 1983 DDR (B): ours FS-101, source FS-801. [Variety Vista](http://varietyvista.com/01b%20LC%20Doubled%20Dies%20Vol%202/DDR%201983.htm)
19. 1946 DDR half (B): ours FS-101, source FS-801. [Variety Vista](http://varietyvista.com/10%20Walking%20Liberty%20Halves/DDRs%201946.htm)
20. 1916 DDO nickel (B): ours FS-401, source FS-101. [Variety Vista](http://varietyvista.com/03%20Buffalo%20Nickels/DDO%201916.htm)
21. 1950-D/S quarter (B, U6): ours FS-501, source FS-601. [NGC](https://www.ngccoin.com/variety-plus/united-states/quarters/washington-quarters-1932-1998/817148/)
22. 1938-D/S nickel (U6): ours FS-501, source FS-511 to FS-515. [Variety Vista](http://varietyvista.com/03%20Buffalo%20Nickels/OMMs%201938-D.htm)
23. 1943/2-P (U6): ours FS-106, source FS-101. FS-106 is a separate doubled die. [Variety Vista](http://varietyvista.com/04a%20JN%20DD%20Vol%201/DDOs%201943-P.htm)
24. 1955 FS-102 (U6): ours "Poor Man's Die Crack", source a genuine doubled die. [Variety Vista](http://varietyvista.com/01a%20LC%20Doubled%20Dies%20Vol%201/DDO%201955.htm)
25. 1970-S FS-101 (B): ours "Small Date", source Large Date DDO. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/lincoln-cents-memorial-reverse-1959-2008/815716/)
26. 1964 quarter FS-801 (U6): ours "Type B Reverse", source DDR. [NGC](https://www.ngccoin.com/variety-plus/united-states/quarters/washington-quarters-1932-1998/817164/)
27. 1955 Bugs Bunny (U6): ours FS-801, source FS-401. [NGC](https://www.ngccoin.com/variety-plus/united-states/half-dollars/franklin-half-dollars-1948-1963/816740/)
28. 1909 FS-1101 and FS-1102 (B): ours "1909-S VDB Key Date" and "S/Horizontal S", source 1909 VDB doubled dies. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/lincoln-cents-wheat-reverse-1909-1958/815509/)
29. 1957-D RPM-1 (U6): ours north, source south. [Variety Vista](http://varietyvista.com/02a%20LC%20RPMs%20Vol%201/RPMs%201957D.htm)
30. 1952-D RPM-1 (U6): ours east, source northwest. [Variety Vista](http://varietyvista.com/02a%20LC%20RPMs%20Vol%201/RPMs%201952D.htm)

**Wrong: Overton, Sheldon and years**
31. 1807 O-101 (all batches): ours Capped Bust, source Draped Bust. [NGC](https://www.ngccoin.com/variety-plus/united-states/half-dollars/draped-bust-half-dollars-1796-1807/817408/)
32. 1816 O-110 (D10): no half dollars were minted in 1816. [Wikipedia](https://en.wikipedia.org/wiki/Half_dollar_(United_States_coin))
33. 1817 "181.7" (U6): ours O-102, source O-103. [NGC](https://www.ngccoin.com/variety-plus/united-states/half-dollars/capped-bust-lettered-edge-half-dollars-1807-1836/817611/)
34. 1832 O-101 (U6): ours Small Letters, source Large Letters. [NGC](https://www.ngccoin.com/variety-plus/united-states/half-dollars/capped-bust-lettered-edge-half-dollars-1807-1836/818013/)
35. 1793 S-9 (U6): ours Lettered Edge, source Vine & Bars. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/chain-and-wreath-cents-1793/811932/)
36. 1796 LIHERTY (U6): ours S-93, source S-103 and S-104. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/draped-bust-cents-1796-1807/812353/)
37. 1797 S-131 (U6): ours "Stems Wreath", source No Stem. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/draped-bust-cents-1796-1807/812482/)
38. S-110 (D10): ours 1804, source 1796. [NGC](https://www.ngccoin.com/variety-plus/united-states/cents/draped-bust-cents-1796-1807/812368/)

**Wrong: rules and designations**
39. `authentication.py`: ours says the 1955 DDO doubles clockwise, source says counterclockwise. [Variety Vista](http://varietyvista.com/01a%20LC%20Doubled%20Dies%20Vol%201/DDO%201955.htm)
40. `grading.py`: ours attributes FSB to NGC. FSB is ANACS's term, and NGC uses FB. [ANACS](https://anacs.com/faqs/), [NGC](https://www.ngccoin.com/coin-grading/scale-designations/strike-characters.aspx)
41. `designation_eligibility.json`: ours allows RD on Flying Eagle cents. NGC limits RD to copper coins, and the Flying Eagle is 88% copper, 12% nickel. The same substring rule admits 1943 steel cents and 1859–64 Indian cents. [NGC](https://www.ngccoin.com/coin-grading/scale-designations/strike-characters.aspx), [Wikipedia](https://en.wikipedia.org/wiki/Flying_Eagle_cent)
42. Same file: ours allows RD and FBL at G-4 and FBL on proofs. NGC applies RD to Mint State and Proof, and ANACS excludes proof Franklins from FBL. [NGC](https://www.ngccoin.com/coin-grading/scale-designations/strike-characters.aspx), [ANACS](https://anacs.com/faqs/)
43. Same file: ours limits PL to about ten series. NGC and ANACS allow it across Mint State coins. [NGC](https://www.ngccoin.com/coin-grading/scale-designations/strike-characters.aspx)
44. `value_drivers.py`: any FS-901 is labeled Wounded Eagle and any FS-902 Cheerios, which catches the 3-Legged Buffalo and Wisconsin Extra Leaf. Its year ranges also flag the 2021 Morgan privy coins in its own catalog as mismatches.

## World coins, bullion and authentication

1. `world_ancient_taxonomy.csv` WLD-AT-002: "1.5 oz Silver Philharmonic", 46.655 g. The only silver Philharmonic is 1 oz with a €1.50 face value. The archived uplift-3 spec asked for this row. https://en.wikipedia.org/wiki/Vienna_Philharmonic_(coin)
2. `world_bullion_years.json`: silver Philharmonics from 1989, 38 mm, reeded. Actual: from 2008, 37 mm, smooth edge. Gold is 30 mm in the pack and 37 mm in reality. Same URL.
3. WLD-ZA-KR-2016: 2016 silver Krugerrand. The series began in 2017. https://en.wikipedia.org/wiki/Krugerrand
4. `world_bullion_years.json`: silver Britannia .9999, 38 mm for all years. Actual: .958, 32.45 g, 40 mm through 2012, then .999, 31.21 g, 38.61 mm. https://en.wikipedia.org/wiki/Britannia_(coin)
5. Same pack: gold Britannia .9999, 30 mm from 1987. Actual: 22k through 2012, 38.61 mm in 2013, 32.69 mm after. Same URL.
6. Same pack: 40 mm Libertad for 1982–1995. Actual: 36 mm. https://en.numista.com/14465
7. `dealer_rules.csv` LIB-AU-1OZ: "pre-1991 22k". Actual: .900. https://en.wikipedia.org/wiki/Libertad_(coin)
8. `counterfeit_diagnostics.csv` DIAG_BUL_MAPLE_AU (2013+) and CML-1OZ / `authentication.py` (2014): gold Maple radial lines. Actual: micro-engraving in 2013, radial lines in 2015. https://en.wikipedia.org/wiki/Canadian_Gold_Maple_Leaf
9. `bullion_and_hallmarks.json`: all fractional gold Maples start in 1979. Actual: 1/4 and 1/10 in 1982, 1/2 in 1986, 1/20 in 1993. Same URL.
10. `world_circulating_majors.json`: Canadian dime 23.33 g, 36 mm. Actual: 2.33 g, 18.03 mm. https://en.wikipedia.org/wiki/Dime_(Canadian_coin)
11. Same pack: UK shilling 28.28 g. Actual: 5.66 g. https://en.wikipedia.org/wiki/Shilling_(British_coin)
12. Same pack: UK £2 at 8.1 g, 26.5 mm. Actual: 12 g, 28.4 mm. https://en.wikipedia.org/wiki/Two_pounds_(British_coin)
13. `constants.py`: pre-1920 Canada is .800. Actual: .925 (see item 10). The 1968 Canadian dollar is .500. Actual: nickel. https://en.wikipedia.org/wiki/Voyageur_dollar
14. `weight_and_metal.py:957`: any 1957–67 Mexican "peso" becomes 16 g at .100. The 1960 10 pesos is 28.888 g at .900. https://en.numista.com/14754
15. WLD-CL-001: 1968 Chile 100 pesos, 13 g of .500 silver. Actual: 20.34 g of .900 gold. https://en.numista.com/34941
16. WLD-PH-001: "M" mint mark for 1903–1912. The Manila mint reopened in 1920. https://en.wikipedia.org/wiki/Coins_of_the_Philippine_peso
17. WLD-DE-001: 50% silver for 1924–1939. From 1933 the 5 RM was .900 and the 2 RM .625. https://de.wikipedia.org/wiki/Reichsmark
18. ANC-D10-ROM-*-AR: .850 fineness for late emperors. Late 3rd-century antoniniani were about 5% silver or less. https://en.wikipedia.org/wiki/Antoninianus
19. DIAG_KEY_1921_WALKER: mint mark on the obverse. It moved to the reverse in 1917. https://en.wikipedia.org/wiki/Walking_Liberty_half_dollar
20. DIAG_BUL_KRUGERRAND_AU, KRUG-1OZ, and the ping profile: 180 reeds. The usual count is 160. The evaluator requires an exact match, so genuine coins fail. https://taxfreegold.co.uk/krugerrandmisinformation.html
21. `authentication.py`: Weinman monogram "on reverse". It is on the obverse. https://en.wikipedia.org/wiki/American_Silver_Eagle
22. `modern_bullion.csv` P6-COMM-002: 2019+ $5 gold is .9999. The 2024 issue is 90%. https://www.oldcoinonline.com/usa-coin/commemorative-coins/5/2024-greatest-generation-5-dollar-gold-coin-value-mintage.php
23. `modern_bullion.csv` and `dealer_rules.csv`: 1/2 and 1/4 oz AGE thickness 2.15 and 1.78 mm. Wikipedia gives 2.24 and 1.83 mm, matching the ping profiles. https://en.wikipedia.org/wiki/American_Gold_Eagle
24. `coin_master_catalog.csv` generated mintages, such as 32,393,499 for the 1996 Silver Eagle (actual 3,603,386). https://en.wikipedia.org/wiki/American_Silver_Eagle_mintage_figures and https://en.wikipedia.org/wiki/American_Platinum_Eagle
25. DIAG_BUL_PAMP_BAR: 2.2 mm thick. Actual: about 1.66 mm. https://www.elemetal.com/bullion/1-oz-pamp-fortuna
26. DIAG_BUL_GEIGER_BAR: 29.5 mm. Actual: 33.5 mm. https://www.geiger-edelmetalle.de/en/silver-bar-geiger-original-1-oz-.999-square-in-capsule-1123659.html
27. REF-VAL-001 and VALCAMBI-COMBI-50G: 50×1 g silver CombiBar. Valcambi lists silver only at 100 g. https://valcambi.com/product/combibar/
28. `bullion_refiners.csv`: Credit Suisse, Baird & Co, and The Royal Mint are tagged LBMA Good Delivery. None is on the current lists. https://www.lbma.org.uk/good-delivery/gold-current-list
29. REF-ENG-001: "Legacy LBMA Refiner (Ceased 1988)". Engelhard listings continued into the late 1990s. https://www.lbma.org.uk/good-delivery/gold-former-list
30. `constants.py` GOLD_22K_EAGLE: 24.4–26.7 MS/m. Published value is about 11.1. https://buyandsellbullion.com/learn/gold-purity-22ct-vs-24ct
31. STOR-012: 65 mm "X65" for the 76.2 mm ATB coin. The fitting capsule is the Z5. https://www.boldpreciousmetals.com/product/3193/air-tite-model-z-direct-fit-z5-capsule-76-2mm

## Paper money

- The 1899 one dollar Lyons-Roberts silver certificate is Fr. 226. Fr. 237 is a 1923 note.
- Serial prefix letters in `NOTE-US-003` are wrong from F onward. https://www.bep.gov/currency/serial-numbers/
- The four claimed 1957B star runs are unsupported.
- 2003A two dollar star notes were issued only for Atlanta.
- `NOTE-US-GC-01` cites a watermark on 1928 gold certificates.
- `NOTE-WLD-001`: 1935 Canadian notes were unilingual.
- `NOTE-WLD-005`: the 100 trillion dollar note has no watermark.
- `collector_sets.csv` gives wrong signatures for 1928E.
- Every Goldback row uses 117 x 66 mm.
- Bulgaria has used the euro as sole legal tender since February 1, 2026. Canadian $1, $2, $25, $500 and $1000 notes lost legal tender status in 2021.

## Trading cards

- Magic: LEA Timetwister 84, MH2 Ragavan 138, LTR Orcish Bowmasters 103. `iconic_seeds.json` has Ancestral Recall at 48 (should be 47) and an invalid Black Lotus `scryfall_id`.
- Pokemon: Shining Gyarados 65, Dragonite V 192. `set_index_seeds.json` mislabels base2 (Jungle) and base3 (Fossil).
- Yu-Gi-Oh: Mirror Force MRD-138, Magic Jammer MRD-128, Ash Blossom MACR-EN036, Ten Thousand Dragon BLAR-EN10K.
- Sports: Celebrini Young Guns 451, Skenes US100, Yamal 27 in 2024-25. Topps flagship football was not issued for 2023 to 2025.
