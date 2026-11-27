# Facts lock

Numbers below are read from the result files in this repository. Compression strain is negative.

## Ground motions

Records: 11. Site class values: B. Licence strings: 1 unique, first is `CC-BY3_0-IT (http://creativecommons.org/licenses/by/3.0/deed.en)`.
Measured Vs30: 403 to 696 m/s. Natural PGA: 0.201742 to 0.531720 g.
Scale factors at 0.25 g: 0.811454 to 2.245325. Scale factors at 0.35 g: 1.136036 to 3.143455.
EN 1998-1 3.2.3.1.2 minimum mean Sa/Se at 0.25 g: 0.9000000000000001. At 0.35 g: 0.9.

## Matrix

Scope: bounding_4. ag = 0.35 g is the four bounding archetypes (bare_3s, dual_L2_3s, dual_L4_3s, dual_L4_6s); estimated full MCE wall time is 1885 s
MCE archetypes: bare_3s, dual_L2_3s, dual_L4_3s, dual_L4_6s.
Workers: 6. Benchmark elapsed 34.05572349997237 s on dual_L4_6s s8r_uncracked, gm 11, 1752 steps.
Resume pool: 6 workers, per-run timeout 180.0 s. Rows already in the journal were not rerun.
Estimated full MCE: 1884.5246072533848 s. Limit: 900.0 s.
Runs: 605. Converged: 588.
Timeout rows: 2. Per-run cap 180.0 s.
Most compressive core strain: -0.049971619. Largest absolute core strain: 0.049971619. Peak tensile steel strain: 0.049901456.

## Paired errors on the long plans

Percent error is (model - uncracked S8R) / |uncracked S8R| on the same record. Median and algebraic maximum.

dual_L2_3s, ag 0.25 g, rigid, midspan_drift: n 11, median -40.18876969227566 %, min -53.49589592403463 %, max -15.269983093806427 %, bootstrap 95% -46.09981986695469 to -28.204452294064016, Wilcoxon p 0.0009765625.
dual_L2_3s, ag 0.25 g, rigid, diaphragm_accel_amp: n 11, median -8.837826063618797 %, min -27.64324146876069 %, max 27.437910180555086 %, bootstrap 95% -18.5626639998204 to 10.501714766852439, Wilcoxon p 0.240234375.
dual_L2_3s, ag 0.25 g, rigid, wall_base_shear: n 11, median 4.667379453126331 %, min -8.439137961326042 %, max 105.34143272997285 %, bootstrap 95% -2.6487952145679015 to 20.295148725528335, Wilcoxon p 0.0830078125.
dual_L2_3s, ag 0.25 g, s8r_cracked, midspan_drift: n 11, median 19.319092991495204 %, min 9.82368532452359 %, max 78.16542488118824 %, bootstrap 95% 15.048386468732813 to 35.15499002654804, Wilcoxon p 0.0009765625.
dual_L2_3s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 11, median 9.923122621441435 %, min -41.152421126108806 %, max 24.47423435664782 %, bootstrap 95% -21.021582336218827 to 17.255204904191178, Wilcoxon p 0.8984375.
dual_L2_3s, ag 0.25 g, s8r_cracked, wall_base_shear: n 11, median 6.980231309691405 %, min -24.124804163571437 %, max 231.20613814959378 %, bootstrap 95% -6.206403699693637 to 125.75838296190965, Wilcoxon p 0.1474609375.
dual_L2_3s, ag 0.25 g, rom_xstrut, midspan_drift: n 11, median 3.955108552882599 %, min -13.256173094683692 %, max 9.592739676593496 %, bootstrap 95% 1.0764064535747628 to 5.668728663668738, Wilcoxon p 0.0673828125.
dual_L2_3s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 11, median 0.6250791225899973 %, min -35.75108417245809 %, max 11.400983479238281 %, bootstrap 95% -10.393501687245001 to 7.791907992254808, Wilcoxon p 0.6376953125.
dual_L2_3s, ag 0.25 g, rom_xstrut, wall_base_shear: n 11, median -0.8156895086995462 %, min -12.908595154359052 %, max 53.13869082611974 %, bootstrap 95% -3.01086949922373 to 15.331692594632676, Wilcoxon p 0.7646484375.
dual_L2_3s, ag 0.25 g, rom_wlock, midspan_drift: n 11, median -21.451561257213474 %, min -32.930117480298684 %, max 4.316003861425162 %, bootstrap 95% -26.144996012610406 to -13.549577855607748, Wilcoxon p 0.001953125.
dual_L2_3s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 11, median -17.194018269707183 %, min -37.614876532648644 %, max 23.053761512517337 %, bootstrap 95% -26.371627681763133 to 11.895800869103383, Wilcoxon p 0.0830078125.
dual_L2_3s, ag 0.25 g, rom_wlock, wall_base_shear: n 11, median 16.340331357956508 %, min -12.896889702400587 %, max 48.32536317541967 %, bootstrap 95% -2.7090090405974387 to 29.600249311629923, Wilcoxon p 0.1015625.
dual_L2_3s, ag 0.35 g, rigid, midspan_drift: n 10, median -36.12648436952961 %, min -48.119235945535536 %, max -33.09428282844188 %, bootstrap 95% -45.88569518394836 to -34.194352766460064, Wilcoxon p 0.001953125.
dual_L2_3s, ag 0.35 g, rigid, diaphragm_accel_amp: n 10, median -0.2438669143709118 %, min -19.837744321683466 %, max 35.57308256855671 %, bootstrap 95% -12.466149795276095 to 27.31134018925549, Wilcoxon p 0.921875.
dual_L2_3s, ag 0.35 g, rigid, wall_base_shear: n 10, median -16.341664652205782 %, min -44.68540252184858 %, max 13.912251661000028 %, bootstrap 95% -29.480970867631775 to 4.724614396552628, Wilcoxon p 0.083984375.
dual_L2_3s, ag 0.35 g, s8r_cracked, midspan_drift: n 9, median 11.14387717156055 %, min -6.578709117563081 %, max 35.02856385516575 %, bootstrap 95% 4.73050214255789 to 32.91658519327606, Wilcoxon p 0.01171875.
dual_L2_3s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 9, median 0.1514433371610032 %, min -38.2548257380047 %, max 28.46982736920366 %, bootstrap 95% -10.669080739392358 to 17.037134262019144, Wilcoxon p 1.0.
dual_L2_3s, ag 0.35 g, s8r_cracked, wall_base_shear: n 9, median -1.7914399861214354 %, min -12.669610199507892 %, max 213.05547053277633 %, bootstrap 95% -11.984694296934716 to 21.49634726009693, Wilcoxon p 0.5703125.
dual_L2_3s, ag 0.35 g, rom_xstrut, midspan_drift: n 9, median 2.1941228115644322 %, min -4.977084048977067 %, max 13.26789551781737 %, bootstrap 95% 0.182826154505021 to 8.744364498676896, Wilcoxon p 0.07421875.
dual_L2_3s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 9, median 2.4601134069495583 %, min -15.645589819302385 %, max 12.532404589332256 %, bootstrap 95% -11.037488824230913 to 4.408841549992088, Wilcoxon p 0.8203125.
dual_L2_3s, ag 0.35 g, rom_xstrut, wall_base_shear: n 9, median -2.451881080735843 %, min -45.689864686988614 %, max 97.1552171419487 %, bootstrap 95% -19.590232789324002 to 43.505948705303624, Wilcoxon p 0.734375.
dual_L2_3s, ag 0.35 g, rom_wlock, midspan_drift: n 10, median -18.12351345920939 %, min -36.54486317321737 %, max -5.766835734436258 %, bootstrap 95% -24.34698352748054 to -10.521215743920827, Wilcoxon p 0.001953125.
dual_L2_3s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 10, median -7.574118166878662 %, min -37.20097742472858 %, max 41.18934551642004 %, bootstrap 95% -15.205880861679077 to 10.25395015833563, Wilcoxon p 0.322265625.
dual_L2_3s, ag 0.35 g, rom_wlock, wall_base_shear: n 10, median 8.432140271544787 %, min -47.52575831824652 %, max 193.16873187353963 %, bootstrap 95% -12.662559247117509 to 52.94796042601335, Wilcoxon p 0.431640625.
dual_L3_3s, ag 0.25 g, rigid, midspan_drift: n 10, median -49.037961462301894 %, min -69.67467257185844 %, max -26.773490051205172 %, bootstrap 95% -60.238851465414236 to -38.752530816696385, Wilcoxon p 0.001953125.
dual_L3_3s, ag 0.25 g, rigid, diaphragm_accel_amp: n 10, median -16.66129139503926 %, min -28.878991509618167 %, max -3.988150235165487 %, bootstrap 95% -22.901677634176863 to -8.080504087142465, Wilcoxon p 0.001953125.
dual_L3_3s, ag 0.25 g, rigid, wall_base_shear: n 10, median -3.5956868353085847 %, min -52.81651178451463 %, max 146.43934701088918 %, bootstrap 95% -9.143391072701505 to 53.9528195451205, Wilcoxon p 0.76953125.
dual_L3_3s, ag 0.25 g, s8r_cracked, midspan_drift: n 10, median 24.79572692917047 %, min 12.344705870414613 %, max 54.95758387484248 %, bootstrap 95% 19.488537857507854 to 39.83787787912791, Wilcoxon p 0.001953125.
dual_L3_3s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 10, median -1.8151159703684243 %, min -32.09356371946392 %, max 41.29714267173102 %, bootstrap 95% -21.17949058167104 to 28.694171671623685, Wilcoxon p 1.0.
dual_L3_3s, ag 0.25 g, s8r_cracked, wall_base_shear: n 10, median -7.412217623970953 %, min -66.75947385503046 %, max 124.18916757134329 %, bootstrap 95% -13.765467951988366 to 17.948511755951664, Wilcoxon p 0.76953125.
dual_L3_3s, ag 0.25 g, rom_xstrut, midspan_drift: n 10, median 5.166045264347688 %, min -0.9864315641803554 %, max 10.448610125250607 %, bootstrap 95% 2.539206612175051 to 6.965335606381151, Wilcoxon p 0.00390625.
dual_L3_3s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 10, median 1.7763901875520938 %, min -16.293343951699455 %, max 54.44087160753668 %, bootstrap 95% -6.380755443507866 to 14.013908666856793, Wilcoxon p 0.625.
dual_L3_3s, ag 0.25 g, rom_xstrut, wall_base_shear: n 10, median -3.7794751237283988 %, min -38.976603129506344 %, max 39.46262833493163 %, bootstrap 95% -15.454747780835806 to 13.669682912155464, Wilcoxon p 0.625.
dual_L3_3s, ag 0.25 g, rom_wlock, midspan_drift: n 10, median -18.53839572275109 %, min -43.333551477714636 %, max -1.816167184405396 %, bootstrap 95% -27.214250779613998 to -13.121816740480941, Wilcoxon p 0.001953125.
dual_L3_3s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 10, median -15.248451479607933 %, min -37.42123731174302 %, max 5.362504993272575 %, bootstrap 95% -32.420605643995245 to -1.023182682612408, Wilcoxon p 0.01953125.
dual_L3_3s, ag 0.25 g, rom_wlock, wall_base_shear: n 10, median 2.770482955045609 %, min -37.385473330519645 %, max 128.81813684588832 %, bootstrap 95% -8.975895908635207 to 32.75525819509251, Wilcoxon p 0.556640625.
dual_L3_3s, ag 0.35, rigid, midspan_drift: no paired rows.
dual_L3_3s, ag 0.35, rigid, diaphragm_accel_amp: no paired rows.
dual_L3_3s, ag 0.35, rigid, wall_base_shear: no paired rows.
dual_L3_3s, ag 0.35, s8r_cracked, midspan_drift: no paired rows.
dual_L3_3s, ag 0.35, s8r_cracked, diaphragm_accel_amp: no paired rows.
dual_L3_3s, ag 0.35, s8r_cracked, wall_base_shear: no paired rows.
dual_L3_3s, ag 0.35, rom_xstrut, midspan_drift: no paired rows.
dual_L3_3s, ag 0.35, rom_xstrut, diaphragm_accel_amp: no paired rows.
dual_L3_3s, ag 0.35, rom_xstrut, wall_base_shear: no paired rows.
dual_L3_3s, ag 0.35, rom_wlock, midspan_drift: no paired rows.
dual_L3_3s, ag 0.35, rom_wlock, diaphragm_accel_amp: no paired rows.
dual_L3_3s, ag 0.35, rom_wlock, wall_base_shear: no paired rows.
dual_L4_3s, ag 0.25 g, rigid, midspan_drift: n 11, median -57.05403044478312 %, min -68.71623578207416 %, max -44.70096257096038 %, bootstrap 95% -67.9959364475128 to -47.921597218816196, Wilcoxon p 0.0009765625.
dual_L4_3s, ag 0.25 g, rigid, diaphragm_accel_amp: n 11, median -4.15111916308126 %, min -42.79533822707559 %, max 55.752890124431545 %, bootstrap 95% -21.94438902503927 to 26.930370873900895, Wilcoxon p 0.7646484375.
dual_L4_3s, ag 0.25 g, rigid, wall_base_shear: n 11, median 5.7385971102925035 %, min -46.43568323960147 %, max 47.26754999015946 %, bootstrap 95% -9.96551965443878 to 39.103517729196405, Wilcoxon p 0.5771484375.
dual_L4_3s, ag 0.25 g, s8r_cracked, midspan_drift: n 10, median 35.75490965467006 %, min -3.1614994211799043 %, max 78.5653209488254 %, bootstrap 95% 9.77568517552249 to 50.081389874106506, Wilcoxon p 0.00390625.
dual_L4_3s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 10, median 17.528262350150666 %, min -40.22114985458894 %, max 116.87863914519987 %, bootstrap 95% -33.60699833514083 to 53.85173844805777, Wilcoxon p 0.845703125.
dual_L4_3s, ag 0.25 g, s8r_cracked, wall_base_shear: n 10, median -12.873113839029322 %, min -42.47971237303281 %, max 59.92286356790429 %, bootstrap 95% -34.79652656247148 to 19.454437541585424, Wilcoxon p 0.625.
dual_L4_3s, ag 0.25 g, rom_xstrut, midspan_drift: n 11, median 5.6804721444892055 %, min -3.334091228768937 %, max 10.016046833968876 %, bootstrap 95% 0.6960661077080326 to 7.007213008256374, Wilcoxon p 0.0185546875.
dual_L4_3s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 11, median -1.2081735859403728 %, min -27.656691543515855 %, max 74.88372577528605 %, bootstrap 95% -8.505811938154416 to 32.50984355182922, Wilcoxon p 0.9658203125.
dual_L4_3s, ag 0.25 g, rom_xstrut, wall_base_shear: n 11, median 4.8756235004498 %, min -64.29147844117921 %, max 26.825982942284433 %, bootstrap 95% -14.525423531226286 to 7.841446799082223, Wilcoxon p 0.9658203125.
dual_L4_3s, ag 0.25 g, rom_wlock, midspan_drift: n 11, median -25.01435467082051 %, min -43.72533369735711 %, max -11.605378861024837 %, bootstrap 95% -32.47554040163602 to -15.771970907185532, Wilcoxon p 0.0009765625.
dual_L4_3s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 11, median 20.906586194687492 %, min -33.5164873140271 %, max 65.45044424594325 %, bootstrap 95% -17.14953412630493 to 42.74805201037182, Wilcoxon p 0.4130859375.
dual_L4_3s, ag 0.25 g, rom_wlock, wall_base_shear: n 11, median 19.475230652256673 %, min -44.27739760097775 %, max 288.2399831201531 %, bootstrap 95% -3.0900720115096063 to 61.81984392413459, Wilcoxon p 0.1474609375.
dual_L4_3s, ag 0.35 g, rigid, midspan_drift: n 10, median -53.4171376420456 %, min -64.12871403292014 %, max -41.27086696506104 %, bootstrap 95% -58.05104510107488 to -50.844833390579154, Wilcoxon p 0.001953125.
dual_L4_3s, ag 0.35 g, rigid, diaphragm_accel_amp: n 10, median -21.527693030270783 %, min -42.87851688014818 %, max 52.45459582661161 %, bootstrap 95% -36.515155632971755 to 3.568645864913634, Wilcoxon p 0.064453125.
dual_L4_3s, ag 0.35 g, rigid, wall_base_shear: n 10, median -42.56872164592059 %, min -73.20252987023319 %, max 44.263777360928316 %, bootstrap 95% -61.67481309393564 to 22.047598418779906, Wilcoxon p 0.130859375.
dual_L4_3s, ag 0.35 g, s8r_cracked, midspan_drift: n 8, median 27.638720450530425 %, min -10.164215682307123 %, max 89.42770817765557 %, bootstrap 95% 4.534618445561684 to 38.24982732635248, Wilcoxon p 0.0234375.
dual_L4_3s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 8, median -16.40788333082941 %, min -40.296744818809586 %, max 63.03976471087093 %, bootstrap 95% -23.03582600704476 to 46.11581181614826, Wilcoxon p 0.546875.
dual_L4_3s, ag 0.35 g, s8r_cracked, wall_base_shear: n 8, median -40.020514395294384 %, min -75.1718553975471 %, max -11.289649880581981 %, bootstrap 95% -65.37376398216155 to -13.66847643158528, Wilcoxon p 0.0078125.
dual_L4_3s, ag 0.35 g, rom_xstrut, midspan_drift: n 10, median 5.640477657839293 %, min -2.26953383214983 %, max 14.28119768365293 %, bootstrap 95% 2.44719383939891 to 7.88169830770898, Wilcoxon p 0.005859375.
dual_L4_3s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 10, median -2.186918388685811 %, min -35.138255687463285 %, max 6.904902328344595 %, bootstrap 95% -17.817784480501903 to 4.2450156041034, Wilcoxon p 0.232421875.
dual_L4_3s, ag 0.35 g, rom_xstrut, wall_base_shear: n 10, median -9.86607430958135 %, min -60.25963382503951 %, max 74.90152310889816 %, bootstrap 95% -46.39472996501224 to 18.67996666196705, Wilcoxon p 0.375.
dual_L4_3s, ag 0.35 g, rom_wlock, midspan_drift: n 10, median -27.04378639023858 %, min -37.65902935235802 %, max -16.095232242114093 %, bootstrap 95% -30.897048589692538 to -21.063131870671, Wilcoxon p 0.001953125.
dual_L4_3s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 10, median -14.661837906470364 %, min -27.28314175850695 %, max 121.51529975549087 %, bootstrap 95% -25.044881486673486 to 19.291421971317945, Wilcoxon p 0.431640625.
dual_L4_3s, ag 0.35 g, rom_wlock, wall_base_shear: n 10, median -46.602450673559616 %, min -57.75037785297115 %, max 152.65009216150915 %, bootstrap 95% -52.441012475023875 to -19.43413454325073, Wilcoxon p 0.048828125.
dual_L4_6s, ag 0.25 g, rigid, midspan_drift: n 11, median -39.15943692406802 %, min -56.18996983282205 %, max -28.78551456363459 %, bootstrap 95% -42.528233261162775 to -31.456562988776405, Wilcoxon p 0.0009765625.
dual_L4_6s, ag 0.25 g, rigid, diaphragm_accel_amp: n 11, median -22.24809660619192 %, min -62.57282881333771 %, max 25.446932737691103 %, bootstrap 95% -41.359411920359626 to 22.723161884375482, Wilcoxon p 0.0673828125.
dual_L4_6s, ag 0.25 g, rigid, wall_base_shear: n 11, median 87.14844717187003 %, min 17.607872647135334 %, max 183.4837053914935 %, bootstrap 95% 55.30971332755822 to 133.79913613506872, Wilcoxon p 0.0009765625.
dual_L4_6s, ag 0.25 g, s8r_cracked, midspan_drift: n 11, median 12.554618630483311 %, min -2.4854333616388296 %, max 41.23948312034737 %, bootstrap 95% 7.784640170510524 to 15.461785951110466, Wilcoxon p 0.0048828125.
dual_L4_6s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 11, median -11.669468235890346 %, min -56.10451865129073 %, max 75.64495241148094 %, bootstrap 95% -30.99082462582348 to 12.893185483258197, Wilcoxon p 0.3203125.
dual_L4_6s, ag 0.25 g, s8r_cracked, wall_base_shear: n 11, median -5.25343682979613 %, min -37.78963715033407 %, max 213.9803897496746 %, bootstrap 95% -17.68806189111004 to 44.1382097469952, Wilcoxon p 0.9658203125.
dual_L4_6s, ag 0.25 g, rom_xstrut, midspan_drift: n 11, median 2.547791094486807 %, min -1.2532317889151268 %, max 7.691050123302581 %, bootstrap 95% 1.0502274388953867 to 3.1528071988590534, Wilcoxon p 0.0048828125.
dual_L4_6s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 11, median 2.808711492907292 %, min -13.70647751020525 %, max 32.85116692376352 %, bootstrap 95% -3.8389679269957484 to 13.47877930615135, Wilcoxon p 0.4130859375.
dual_L4_6s, ag 0.25 g, rom_xstrut, wall_base_shear: n 11, median -0.028725135018152166 %, min -28.022152570639573 %, max 60.46594963186615 %, bootstrap 95% -17.005974150633975 to 17.56867161750425, Wilcoxon p 0.8984375.
dual_L4_6s, ag 0.25 g, rom_wlock, midspan_drift: n 11, median -7.995246960350021 %, min -22.481652719099408 %, max 9.085248091673966 %, bootstrap 95% -19.0583010878785 to -3.3734115292278726, Wilcoxon p 0.0068359375.
dual_L4_6s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 11, median -3.7504185819302447 %, min -37.776191354300146 %, max 64.42084600018146 %, bootstrap 95% -30.99041352151074 to 33.05604283546669, Wilcoxon p 0.8984375.
dual_L4_6s, ag 0.25 g, rom_wlock, wall_base_shear: n 11, median 35.03356921319301 %, min -18.992966086499933 %, max 233.85801942086982 %, bootstrap 95% 9.711660953773478 to 56.623069795040635, Wilcoxon p 0.009765625.
dual_L4_6s, ag 0.35 g, rigid, midspan_drift: n 10, median -41.8941271137885 %, min -47.62553715757964 %, max -24.524191045644148 %, bootstrap 95% -46.028962557504094 to -33.24910900750581, Wilcoxon p 0.001953125.
dual_L4_6s, ag 0.35 g, rigid, diaphragm_accel_amp: n 10, median -29.12738294163852 %, min -56.616382240949626 %, max 98.39536991364271 %, bootstrap 95% -48.037995400225796 to 10.988361375467436, Wilcoxon p 0.083984375.
dual_L4_6s, ag 0.35 g, rigid, wall_base_shear: n 10, median 59.29585768273238 %, min -31.71220288908622 %, max 222.11193232533714 %, bootstrap 95% 34.4186127922733 to 88.38325613495593, Wilcoxon p 0.048828125.
dual_L4_6s, ag 0.35 g, s8r_cracked, midspan_drift: n 9, median 10.668130146925444 %, min 1.1955175487194436 %, max 30.585590811165492 %, bootstrap 95% 7.452122286106948 to 27.40582115745982, Wilcoxon p 0.00390625.
dual_L4_6s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 9, median 3.627842839551189 %, min -44.59236202696618 %, max 103.13000628053703 %, bootstrap 95% -33.6992850180968 to 73.99889273571797, Wilcoxon p 0.91015625.
dual_L4_6s, ag 0.35 g, s8r_cracked, wall_base_shear: n 9, median -14.054644465005712 %, min -57.29182942354135 %, max 51.02295552484989 %, bootstrap 95% -46.99232739293967 to 15.470469337707007, Wilcoxon p 0.30078125.
dual_L4_6s, ag 0.35 g, rom_xstrut, midspan_drift: n 9, median 2.0529008792302292 %, min -2.052384879811893 %, max 4.1920950028567185 %, bootstrap 95% 0.5685219444418971 to 4.136332689914819, Wilcoxon p 0.0390625.
dual_L4_6s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 9, median 3.009775349343371 %, min -9.292151194172444 %, max 46.013004423082805 %, bootstrap 95% -0.7508555089252258 to 15.665139460195132, Wilcoxon p 0.359375.
dual_L4_6s, ag 0.35 g, rom_xstrut, wall_base_shear: n 9, median -6.860807231038423 %, min -54.075371184027745 %, max 30.6800496471407 %, bootstrap 95% -35.281515141567624 to 25.503744533592076, Wilcoxon p 0.359375.
dual_L4_6s, ag 0.35 g, rom_wlock, midspan_drift: n 10, median -12.102814315353054 %, min -22.380408341537457 %, max 10.584219736954909 %, bootstrap 95% -20.165499105621436 to -1.7873526535578994, Wilcoxon p 0.013671875.
dual_L4_6s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 10, median 9.065032145296748 %, min -45.060683237744 %, max 88.0554326024398 %, bootstrap 95% -13.621983470885883 to 32.08749218173057, Wilcoxon p 0.431640625.
dual_L4_6s, ag 0.35 g, rom_wlock, wall_base_shear: n 10, median 13.645447812220352 %, min -50.510370436646234 %, max 165.731701413729 %, bootstrap 95% -15.4009642144626 to 73.99077218659303, Wilcoxon p 0.4921875.

## Dimensionless law

Chosen law: two_dof_ductility. Rule: higher one-to-one R^2 of median mid-span drift percent error.
R2 0.71535230005656. RMSE 11.423719738844271 percentage points. Maximum absolute residual 36.278641939159215. n 44.
Appendage R2 -33.60497229330412. Two-DOF CQC R2 0.5820184473962993. Code-spectrum CQC R2 0.4855607163979989. Ductility-adjusted CQC R2 0.71535230005656.
Analytical Td/Tw crossings of the chosen law, at the median tested alpha:
rigid: rho at -10% 0.32062625877206746, at -20% 0.46432436795214338, at +5% none, at +10% none.
xstrut: rho at -10% none, at -20% none, at +5% 0.60718504706746168, at +10% none.
wlock: rho at -10% 0.41246185257573831, at -20% 0.62144576907773275, at +5% none, at +10% none.
cracked: rho at -10% none, at -20% none, at +5% 0.21447376184635031, at +10% 0.29255197328724419.
Empirical crossings are in `results/error_law_fit.json` under empirical_thresholds.

## Provenance

The NLTHA engine is `partC_building/wall_frame_nltha.py`. Diaphragm factors are stiffness ratios K_test/K_S8R: X-strut 0.88699471 (0.11915/0.13433), w-lock 2.39952438 (0.02018/0.00841), and 0.50 for cracking. Free S8R continuum on the rise 0.60 m shell is 0.02018 mm. w-locked S8R is 0.00841 mm. The Timoshenko beam is 0.01743 mm. The printed -51.75% is u_wlock against that beam, and K_wlock/K_Timoshenko = 2.0725. The printed +12.74% is the extra X-strut deflection. It is not the stiffness factor. Peak wall drift and peak mid-span drift are interstorey drift ratios. On the bare frame the wall-base-shear column is the total base shear. Core strain is the most compressive confined-fiber strain at Gauss point 1 of the plastic-hinge dispBeamColumn. Steel strain is the peak tensile bar strain at that same point.

