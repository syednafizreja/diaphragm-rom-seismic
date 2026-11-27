# Facts lock

Numbers below are read from the result files in this repository. Compression strain is negative.

## Ground motions

Records: 11. Site class values: B. Licence strings: 1 unique, first is `CC-BY3_0-IT (http://creativecommons.org/licenses/by/3.0/deed.en)`.
Measured Vs30: 403 to 696 m/s. Natural PGA: 0.126168 to 0.488549 g.
Scale factors at 0.25 g: 0.500000 to 2.500000. Scale factors at 0.35 g: 0.500000 to 3.500000.
EN 1998-1 3.2.3.1.2 minimum mean Sa/Se at 0.25 g: 0.9. At 0.35 g: 0.8999999999999999.

## Matrix

Scope: bounding_4. estimated full MCE wall time exceeds 15 min; ag = 0.35 g is limited to the four bounding archetypes
MCE archetypes: bare_3s, dual_L2_3s, dual_L4_3s, dual_L4_6s.
Workers: 12. Benchmark elapsed 93.44420909998007 s on dual_L4_6s s8r_uncracked, gm 2, 3995 steps.
Resume pool: 6 workers, per-run timeout 120.0 s. Rows already in the journal were not rerun.
Estimated full MCE: 2542.267394710657 s. Limit: 900.0 s.
Runs: 605. Converged: 444.
Timeout rows: 2. Per-run cap 120.0 s.
Most compressive core strain: -6.01462398699617. Least compressive stored core strain: -2.1935541825876594e-05.

## Paired errors on the long plans

Percent error is (model - uncracked S8R) / |uncracked S8R| on the same record. Median and algebraic maximum.

dual_L4_3s, ag 0.25 g, rigid, midspan_drift: n 7, median -71.27604698894487 %, min -87.52067170839317 %, max -55.0489512852142 %, bootstrap 95% -81.76450041634577 to -60.21379983188493, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.25 g, rigid, diaphragm_accel_amp: n 7, median -58.964732282509566 %, min -68.15155451491995 %, max -28.794146078379857 %, bootstrap 95% -64.28678068657008 to -40.82703514157252, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.25 g, rigid, wall_base_shear: n 7, median 204.04728297014958 %, min 174.4227370571114 %, max 461.58546072579963 %, bootstrap 95% 193.2996105661235 to 451.6052990883832, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.25 g, s8r_cracked, midspan_drift: n 7, median 19.91560585213111 %, min 4.712167976868174 %, max 27.017227974527653 %, bootstrap 95% 7.259222868555478 to 24.512830314694252, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 7, median -7.241371593242492 %, min -32.23465126283233 %, max 26.738818056013375 %, bootstrap 95% -27.274712850445486 to 15.436471039305347, Wilcoxon p 0.375.
dual_L4_3s, ag 0.25 g, s8r_cracked, wall_base_shear: n 7, median -26.511906533004613 %, min -35.007194832423856 %, max 58.96314294594758 %, bootstrap 95% -31.86040919400255 to -22.893813776471834, Wilcoxon p 0.21875.
dual_L4_3s, ag 0.25 g, rom_xstrut, midspan_drift: n 7, median -2.39676159551583 %, min -4.199694371644848 %, max 8.107292067454344 %, bootstrap 95% -4.1611473335171825 to 2.218173557290179, Wilcoxon p 0.8125.
dual_L4_3s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 7, median -0.9865276001328187 %, min -15.718367994473745 %, max 7.220255689262702 %, bootstrap 95% -7.471946799589797 to 0.18219566202407178, Wilcoxon p 0.21875.
dual_L4_3s, ag 0.25 g, rom_xstrut, wall_base_shear: n 7, median 2.9673774774602495 %, min -5.891941640893148 %, max 9.809755311804128 %, bootstrap 95% -3.4751966894856166 to 8.534873769858605, Wilcoxon p 0.296875.
dual_L4_3s, ag 0.25 g, rom_wlock, midspan_drift: n 7, median 20.35703250861643 %, min 5.630204993906538 %, max 29.601359727070864 %, bootstrap 95% 7.867192839577018 to 25.37427007376147, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 7, median -8.128397578679039 %, min -34.06551900822421 %, max 25.540859436939567 %, bootstrap 95% -27.609480838659632 to 24.9145743621694, Wilcoxon p 0.375.
dual_L4_3s, ag 0.25 g, rom_wlock, wall_base_shear: n 7, median -25.496523435505587 %, min -37.83387441371547 %, max 57.03977030331766 %, bootstrap 95% -32.035566252083726 to -23.663190068976405, Wilcoxon p 0.21875.
dual_L4_3s, ag 0.35 g, rigid, midspan_drift: n 7, median -71.27604698894487 %, min -81.76450041634577 %, max -55.0489512852142 %, bootstrap 95% -78.83233202536411 to -60.21379983188493, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.35 g, rigid, diaphragm_accel_amp: n 7, median -58.964732282509566 %, min -65.89019989974192 %, max -28.794146047348363 %, bootstrap 95% -64.2867807048266 to -40.827035130603875, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.35 g, rigid, wall_base_shear: n 7, median 204.04728297014958 %, min 63.23250066675363 %, max 461.58546072579963 %, bootstrap 95% 174.4227370571114 to 451.6052990883832, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.35 g, s8r_cracked, midspan_drift: n 7, median 19.93455497011856 %, min 4.712167976868174 %, max 27.017227974527653 %, bootstrap 95% 7.259222868555478 to 24.512830314694252, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 7, median -7.241371584290763 %, min -32.2346512974738 %, max 26.73881806773502 %, bootstrap 95% -27.274712838466897 to 15.436471076071923, Wilcoxon p 0.375.
dual_L4_3s, ag 0.35 g, s8r_cracked, wall_base_shear: n 7, median -26.511906533004613 %, min -35.007194832423856 %, max 58.96314294594758 %, bootstrap 95% -31.86040919400255 to -16.337290209912695, Wilcoxon p 0.15625.
dual_L4_3s, ag 0.35 g, rom_xstrut, midspan_drift: n 7, median -2.39676159551583 %, min -5.069757278335441 %, max 8.107292067454344 %, bootstrap 95% -4.199694371644848 to 2.218173557290179, Wilcoxon p 0.6875.
dual_L4_3s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 7, median -0.9865276001328187 %, min -15.718368000931385 %, max 7.220255689787389 %, bootstrap 95% -7.471946800133451 to -0.007016184077194208, Wilcoxon p 0.15625.
dual_L4_3s, ag 0.35 g, rom_xstrut, wall_base_shear: n 7, median 2.9673774774602495 %, min -5.891941640893148 %, max 8.534873769858605 %, bootstrap 95% -3.4751966894856166 to 5.448986951436, Wilcoxon p 0.296875.
dual_L4_3s, ag 0.35 g, rom_wlock, midspan_drift: n 7, median 20.35703250861643 %, min 5.630204993906538 %, max 29.601359727070864 %, bootstrap 95% 7.867192839577018 to 25.37427007376147, Wilcoxon p 0.015625.
dual_L4_3s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 7, median -8.12839732989183 %, min -34.06551904192974 %, max 25.540859448550414 %, bootstrap 95% -27.609480826793508 to 24.914574385324293, Wilcoxon p 0.375.
dual_L4_3s, ag 0.35 g, rom_wlock, wall_base_shear: n 7, median -25.496523435505587 %, min -37.83387441371547 %, max 57.03977030331766 %, bootstrap 95% -32.035566252083726 to -17.405299207121853, Wilcoxon p 0.15625.
dual_L4_6s, ag 0.25 g, rigid, midspan_drift: n 7, median -47.53765346899734 %, min -56.02196952474166 %, max -35.133553711642115 %, bootstrap 95% -49.277354687184996 to -38.391154964924255, Wilcoxon p 0.015625.
dual_L4_6s, ag 0.25 g, rigid, diaphragm_accel_amp: n 7, median -9.976923737566699 %, min -37.90076276020258 %, max 19.847423674962947 %, bootstrap 95% -25.85727358694631 to 14.42728877085042, Wilcoxon p 0.375.
dual_L4_6s, ag 0.25 g, rigid, wall_base_shear: n 7, median 94.72242969818406 %, min 22.61359892828371 %, max 148.5279327495685 %, bootstrap 95% 26.196012093929667 to 113.07939593581699, Wilcoxon p 0.015625.
dual_L4_6s, ag 0.25 g, s8r_cracked, midspan_drift: n 7, median 3.187691908093879 %, min -5.183068386502714 %, max 76.62194137352168 %, bootstrap 95% 1.2475469797250438 to 24.80146046297041, Wilcoxon p 0.109375.
dual_L4_6s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 7, median -11.706159836070563 %, min -34.61206070788613 %, max 75.99446073796292 %, bootstrap 95% -28.30900653950414 to 20.29846156725255, Wilcoxon p 0.8125.
dual_L4_6s, ag 0.25 g, s8r_cracked, wall_base_shear: n 7, median -8.94039724110159 %, min -29.702986016345257 %, max 4.720448083871162 %, bootstrap 95% -15.675838974497585 to -3.4939745254167196, Wilcoxon p 0.078125.
dual_L4_6s, ag 0.25 g, rom_xstrut, midspan_drift: n 7, median -1.9622645143745645 %, min -7.50329761503962 %, max 2.3198855168759303 %, bootstrap 95% -4.9065771476809505 to 1.480330509807458, Wilcoxon p 0.078125.
dual_L4_6s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 7, median 1.4063694067268155 %, min -6.3156708650156945 %, max 7.64383175230546 %, bootstrap 95% -5.003751163686726 to 4.779501497107221, Wilcoxon p 0.8125.
dual_L4_6s, ag 0.25 g, rom_xstrut, wall_base_shear: n 7, median 4.862849929895894 %, min 0.09218670680277136 %, max 12.436430503926042 %, bootstrap 95% 0.47253185303455836 to 11.595998185691483, Wilcoxon p 0.015625.
dual_L4_6s, ag 0.25 g, rom_wlock, midspan_drift: n 7, median 4.425914051581644 %, min -2.613138934481832 %, max 84.52399452124239 %, bootstrap 95% -0.23441939615327345 to 24.655414229604368, Wilcoxon p 0.15625.
dual_L4_6s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 7, median -9.960547565363424 %, min -35.85669607115635 %, max 81.24720117194153 %, bootstrap 95% -30.322472023209123 to 19.537659165940962, Wilcoxon p 1.0.
dual_L4_6s, ag 0.25 g, rom_wlock, wall_base_shear: n 7, median -9.404154992287737 %, min -29.198136224029625 %, max 4.471651561070286 %, bootstrap 95% -15.166309970613842 to -4.156536886245946, Wilcoxon p 0.078125.
dual_L4_6s, ag 0.35 g, rigid, midspan_drift: n 6, median -47.01943190497307 %, min -56.02196952474166 %, max -35.133553711642115 %, bootstrap 95% -52.64966210596333 to -36.76235433828319, Wilcoxon p 0.03125.
dual_L4_6s, ag 0.35 g, rigid, diaphragm_accel_amp: n 6, median 0.7326094311964795 %, min -37.900762736901356 %, max 19.847423674962947 %, bootstrap 95% -31.87901817176367 to 17.137356234784654, Wilcoxon p 0.6875.
dual_L4_6s, ag 0.35 g, rigid, wall_base_shear: n 6, median 103.63031352742934 %, min 26.196012093929667 %, max 148.5279327495685 %, bootstrap 95% 54.68763883361919 to 130.80366434269274, Wilcoxon p 0.03125.
dual_L4_6s, ag 0.35 g, s8r_cracked, midspan_drift: n 6, median 2.566379339712987 %, min -5.183068386502714 %, max 76.62194137352168 %, bootstrap 95% -1.967760703388835 to 50.711700918246045, Wilcoxon p 0.21875.
dual_L4_6s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 6, median -12.376290345141765 %, min -34.61206057115886 %, max 75.99446070781653 %, bootstrap 95% -31.460533564845953 to 41.89634933961397, Wilcoxon p 0.5625.
dual_L4_6s, ag 0.35 g, s8r_cracked, wall_base_shear: n 6, median -9.247674702556044 %, min -29.702986016345257 %, max 4.720448083871162 %, bootstrap 95% -22.689412495421422 to 0.6132367792272211, Wilcoxon p 0.15625.
dual_L4_6s, ag 0.35 g, rom_xstrut, midspan_drift: n 6, median -1.7267103107608959 %, min -7.50329761503962 %, max 2.3198855168759303 %, bootstrap 95% -4.837545636294073 to 1.900108013341694, Wilcoxon p 0.15625.
dual_L4_6s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 6, median 1.7857929020463232 %, min -5.0037511799587975 %, max 7.64383175230546 %, bootstrap 95% -2.815884147392448 to 6.211666636789566, Wilcoxon p 0.3125.
dual_L4_6s, ag 0.35 g, rom_xstrut, wall_base_shear: n 6, median 6.451229839179502 %, min 0.47253185303455836 %, max 12.436430503926042 %, bootstrap 95% 1.1111488453244718 to 12.016214344808763, Wilcoxon p 0.03125.
dual_L4_6s, ag 0.35 g, rom_wlock, midspan_drift: n 6, median 2.7920683459778197 %, min -2.613138934481832 %, max 84.52399452124239 %, bootstrap 95% -1.4237791653175527 to 53.9059706013379, Wilcoxon p 0.3125.
dual_L4_6s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 6, median -11.324113436204062 %, min -35.85669593732653 %, max 81.24720114089538 %, bootstrap 95% -33.08958398951506 to 47.34471214939051, Wilcoxon p 0.84375.
dual_L4_6s, ag 0.35 g, rom_wlock, wall_base_shear: n 6, median -9.421075947102375 %, min -29.198136224029625 %, max 4.471651561070286 %, bootstrap 95% -22.18222309732173 to 0.15755733741216993, Wilcoxon p 0.15625.

## Dimensionless law

Chosen law: two_dof. Rule: higher one-to-one R^2 of median mid-span drift percent error.
R2 0.1566041550304026. RMSE 30.18101019970701 percentage points. Maximum absolute residual 58.336309639317946. n 44.
Appendage R2 -6.591918016457457. Two-DOF R2 0.1566041550304026.
Analytical Td/Tw crossings of the chosen law, at the median tested alpha:
rigid: rho at -10% 0.31882586883378461, at -20% 0.4612290701775405, at +5% none, at +10% none.
xstrut: rho at -10% none, at -20% none, at +5% none, at +10% none.
wlock: rho at -10% 1.1037995197548209, at -20% none, at +5% 0.20339148703987772, at +10% 0.27399798543407444.
cracked: rho at -10% 1.1532908484640787, at -20% none, at +5% 0.21013794823163112, at +10% 0.28324709094889178.
Empirical crossings are in `results/error_law_fit.json` under empirical_thresholds.

## Provenance

The NLTHA engine is `partC_building/wall_frame_nltha.py`. Diaphragm factors are the recorded X-strut error +12.74%, the recorded w-lock error -51.75%, and half of the uncracked S8R stiffness for cracking. Peak wall drift and peak mid-span drift are interstorey drift ratios. On the bare frame the wall-base-shear column is the total base shear. Core strain is the most compressive confined-fiber strain at hinge sections 1 and 6.

