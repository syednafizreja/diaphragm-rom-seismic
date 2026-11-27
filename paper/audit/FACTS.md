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
Runs: 605. Converged: 577.
Timeout rows: 5. Per-run cap 180.0 s.
Most compressive core strain: -0.049971619. Largest absolute core strain: 0.049971619. Peak tensile steel strain: 0.049729696.

## Paired errors on the long plans

Percent error is (model - uncracked S8R) / |uncracked S8R| on the same record. Median and algebraic maximum.

dual_L4_3s, ag 0.25 g, rigid, midspan_drift: n 11, median -57.05403044478312 %, min -68.71623578207416 %, max -44.70096257096038 %, bootstrap 95% -67.9959364475128 to -47.921597218816196, Wilcoxon p 0.0009765625.
dual_L4_3s, ag 0.25 g, rigid, diaphragm_accel_amp: n 11, median -4.15111916308126 %, min -42.79533822707559 %, max 55.752890124431545 %, bootstrap 95% -21.94438902503927 to 26.930370873900895, Wilcoxon p 0.7646484375.
dual_L4_3s, ag 0.25 g, rigid, wall_base_shear: n 11, median 5.7385971102925035 %, min -46.43568323960147 %, max 47.26754999015946 %, bootstrap 95% -9.96551965443878 to 39.103517729196405, Wilcoxon p 0.5771484375.
dual_L4_3s, ag 0.25 g, s8r_cracked, midspan_drift: n 10, median 35.75490965467006 %, min -3.1614994211799043 %, max 78.5653209488254 %, bootstrap 95% 9.77568517552249 to 50.081389874106506, Wilcoxon p 0.00390625.
dual_L4_3s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 10, median 17.528262350150666 %, min -40.22114985458894 %, max 116.87863914519987 %, bootstrap 95% -33.60699833514083 to 53.85173844805777, Wilcoxon p 0.845703125.
dual_L4_3s, ag 0.25 g, s8r_cracked, wall_base_shear: n 10, median -12.873113839029322 %, min -42.47971237303281 %, max 59.92286356790429 %, bootstrap 95% -34.79652656247148 to 27.961513231182423, Wilcoxon p 0.625.
dual_L4_3s, ag 0.25 g, rom_xstrut, midspan_drift: n 10, median -5.556281157370357 %, min -12.787365637736809 %, max -0.5528030000485632 %, bootstrap 95% -6.785517552016867 to -1.3135586504746655, Wilcoxon p 0.001953125.
dual_L4_3s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 10, median 5.777644122977193 %, min -7.081098849987612 %, max 82.98320929476711 %, bootstrap 95% 1.6014315938170356 to 43.93099041441728, Wilcoxon p 0.01953125.
dual_L4_3s, ag 0.25 g, rom_xstrut, wall_base_shear: n 10, median -1.8124320608208628 %, min -22.511216207615064 %, max 21.274206843979368 %, bootstrap 95% -10.007465271110952 to 5.280293059956355, Wilcoxon p 0.431640625.
dual_L4_3s, ag 0.25 g, rom_wlock, midspan_drift: n 10, median 37.101638243476614 %, min -11.97695102401873 %, max 79.84059246559106 %, bootstrap 95% 5.2731640395269235 to 50.79353130613073, Wilcoxon p 0.013671875.
dual_L4_3s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 10, median 10.420449867690422 %, min -43.94072227278628 %, max 97.59603890221811 %, bootstrap 95% -33.675670086803265 to 46.59146079312105, Wilcoxon p 0.76953125.
dual_L4_3s, ag 0.25 g, rom_wlock, wall_base_shear: n 10, median -20.086588471394798 %, min -57.95019865278188 %, max 23.823986747336054 %, bootstrap 95% -41.74500466151547 to 6.166094554432706, Wilcoxon p 0.083984375.
dual_L4_3s, ag 0.35 g, rigid, midspan_drift: n 10, median -53.4171376420456 %, min -64.12871403292014 %, max -41.27086696506104 %, bootstrap 95% -58.05104510107488 to -50.844833390579154, Wilcoxon p 0.001953125.
dual_L4_3s, ag 0.35 g, rigid, diaphragm_accel_amp: n 10, median -21.527693030270783 %, min -42.87851688014818 %, max 52.45459582661161 %, bootstrap 95% -36.515155632971755 to 3.568645864913634, Wilcoxon p 0.064453125.
dual_L4_3s, ag 0.35 g, rigid, wall_base_shear: n 10, median -42.56872164592059 %, min -73.20252987023319 %, max 44.263777360928316 %, bootstrap 95% -61.67481309393564 to 22.047598418779906, Wilcoxon p 0.130859375.
dual_L4_3s, ag 0.35 g, s8r_cracked, midspan_drift: n 8, median 27.638720450530425 %, min -10.164215682307123 %, max 89.42770817765557 %, bootstrap 95% 4.534618445561684 to 38.24982732635248, Wilcoxon p 0.0234375.
dual_L4_3s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 8, median -16.40788333082941 %, min -40.296744818809586 %, max 63.03976471087093 %, bootstrap 95% -23.03582600704476 to 46.11581181614826, Wilcoxon p 0.546875.
dual_L4_3s, ag 0.35 g, s8r_cracked, wall_base_shear: n 8, median -40.020514395294384 %, min -75.1718553975471 %, max -11.289649880581981 %, bootstrap 95% -65.37376398216155 to -12.903303941881683, Wilcoxon p 0.0078125.
dual_L4_3s, ag 0.35 g, rom_xstrut, midspan_drift: n 10, median -5.593838155666592 %, min -8.73777242491196 %, max -2.9818637483613615 %, bootstrap 95% -7.3096007882398695 to -4.002630063566065, Wilcoxon p 0.001953125.
dual_L4_3s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 10, median 14.751188851490376 %, min -10.42066642563433 %, max 37.7951126580578 %, bootstrap 95% -1.4920140083925053 to 26.165154458416005, Wilcoxon p 0.064453125.
dual_L4_3s, ag 0.35 g, rom_xstrut, wall_base_shear: n 10, median -11.339277345730455 %, min -60.972549226494465 %, max 36.497463795257886 %, bootstrap 95% -52.13759266891186 to 14.204399524136793, Wilcoxon p 0.10546875.
dual_L4_3s, ag 0.35 g, rom_wlock, midspan_drift: n 7, median 12.383186603134588 %, min -10.077691094701708 %, max 93.14775202689081 %, bootstrap 95% 3.0584656029295396 to 35.166797829884686, Wilcoxon p 0.078125.
dual_L4_3s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 7, median -19.808528023352697 %, min -36.98498198890763 %, max 41.93167856253567 %, bootstrap 95% -29.10607617295531 to 11.841872441315276, Wilcoxon p 0.296875.
dual_L4_3s, ag 0.35 g, rom_wlock, wall_base_shear: n 7, median -42.78976480114399 %, min -75.50594038946927 %, max -13.181302953509263 %, bootstrap 95% -66.79225985910216 to -28.871838469915094, Wilcoxon p 0.015625.
dual_L4_6s, ag 0.25 g, rigid, midspan_drift: n 11, median -39.15943692406802 %, min -56.18996983282205 %, max -28.78551456363459 %, bootstrap 95% -42.528233261162775 to -31.456562988776405, Wilcoxon p 0.0009765625.
dual_L4_6s, ag 0.25 g, rigid, diaphragm_accel_amp: n 11, median -22.24809660619192 %, min -62.57282881333771 %, max 25.446932737691103 %, bootstrap 95% -41.359411920359626 to 22.723161884375482, Wilcoxon p 0.0673828125.
dual_L4_6s, ag 0.25 g, rigid, wall_base_shear: n 11, median 87.14844717187003 %, min 17.607872647135334 %, max 183.4837053914935 %, bootstrap 95% 55.30971332755822 to 133.79913613506872, Wilcoxon p 0.0009765625.
dual_L4_6s, ag 0.25 g, s8r_cracked, midspan_drift: n 11, median 12.554618630483311 %, min -2.4854333616388296 %, max 41.23948312034737 %, bootstrap 95% 7.784640170510524 to 15.461785951110466, Wilcoxon p 0.0048828125.
dual_L4_6s, ag 0.25 g, s8r_cracked, diaphragm_accel_amp: n 11, median -11.669468235890346 %, min -56.10451865129073 %, max 75.64495241148094 %, bootstrap 95% -30.99082462582348 to 12.893185483258197, Wilcoxon p 0.3203125.
dual_L4_6s, ag 0.25 g, s8r_cracked, wall_base_shear: n 11, median -5.25343682979613 %, min -37.78963715033407 %, max 213.9803897496746 %, bootstrap 95% -17.68806189111004 to 44.1382097469952, Wilcoxon p 0.9658203125.
dual_L4_6s, ag 0.25 g, rom_xstrut, midspan_drift: n 10, median -2.348953795576571 %, min -3.6626153770201864 %, max 0.8414117345674911 %, bootstrap 95% -2.8800107999163327 to -0.8743777621816702, Wilcoxon p 0.009765625.
dual_L4_6s, ag 0.25 g, rom_xstrut, diaphragm_accel_amp: n 10, median -3.28104535369191 %, min -37.917391063322704 %, max 60.289859080479715 %, bootstrap 95% -14.197388143686032 to 6.691351412809301, Wilcoxon p 0.556640625.
dual_L4_6s, ag 0.25 g, rom_xstrut, wall_base_shear: n 10, median 1.6896178302319118 %, min -25.33075187066794 %, max 55.89317107077735 %, bootstrap 95% -1.0070073126374646 to 14.796485345802132, Wilcoxon p 0.275390625.
dual_L4_6s, ag 0.25 g, rom_wlock, midspan_drift: n 11, median 13.114379421317146 %, min -2.397371776087403 %, max 43.1970219146436 %, bootstrap 95% 8.741666958027503 to 16.782019128704846, Wilcoxon p 0.0048828125.
dual_L4_6s, ag 0.25 g, rom_wlock, diaphragm_accel_amp: n 11, median -16.830063775435143 %, min -58.29237416096932 %, max 85.51216312730433 %, bootstrap 95% -33.49761238874584 to 27.088662964495253, Wilcoxon p 0.3203125.
dual_L4_6s, ag 0.25 g, rom_wlock, wall_base_shear: n 11, median 8.216242018249847 %, min -37.66576051750244 %, max 351.7059237632985 %, bootstrap 95% -19.206562548410737 to 55.71545585645084, Wilcoxon p 0.46484375.
dual_L4_6s, ag 0.35 g, rigid, midspan_drift: n 10, median -41.8941271137885 %, min -47.62553715757964 %, max -24.524191045644148 %, bootstrap 95% -46.028962557504094 to -33.24910900750581, Wilcoxon p 0.001953125.
dual_L4_6s, ag 0.35 g, rigid, diaphragm_accel_amp: n 10, median -29.12738294163852 %, min -56.616382240949626 %, max 98.39536991364271 %, bootstrap 95% -48.037995400225796 to 10.988361375467436, Wilcoxon p 0.083984375.
dual_L4_6s, ag 0.35 g, rigid, wall_base_shear: n 10, median 59.29585768273238 %, min -31.71220288908622 %, max 222.11193232533714 %, bootstrap 95% 34.4186127922733 to 88.38325613495593, Wilcoxon p 0.048828125.
dual_L4_6s, ag 0.35 g, s8r_cracked, midspan_drift: n 9, median 10.668130146925444 %, min 1.1955175487194436 %, max 30.585590811165492 %, bootstrap 95% 7.452122286106948 to 27.40582115745982, Wilcoxon p 0.00390625.
dual_L4_6s, ag 0.35 g, s8r_cracked, diaphragm_accel_amp: n 9, median 3.627842839551189 %, min -44.59236202696618 %, max 103.13000628053703 %, bootstrap 95% -33.6992850180968 to 73.99889273571797, Wilcoxon p 0.91015625.
dual_L4_6s, ag 0.35 g, s8r_cracked, wall_base_shear: n 9, median -14.054644465005712 %, min -57.29182942354135 %, max 51.02295552484989 %, bootstrap 95% -46.99232739293967 to 15.470469337707007, Wilcoxon p 0.30078125.
dual_L4_6s, ag 0.35 g, rom_xstrut, midspan_drift: n 10, median -2.641953698776483 %, min -5.933756450394754 %, max 2.1832561783508027 %, bootstrap 95% -4.127335833868528 to -0.703257472932686, Wilcoxon p 0.02734375.
dual_L4_6s, ag 0.35 g, rom_xstrut, diaphragm_accel_amp: n 10, median -5.3129133129537855 %, min -16.491374208778016 %, max 8.637092464353167 %, bootstrap 95% -10.871403201734102 to 4.682224458082208, Wilcoxon p 0.322265625.
dual_L4_6s, ag 0.35 g, rom_xstrut, wall_base_shear: n 10, median -14.42015476117696 %, min -51.61750779011825 %, max 43.27853876215058 %, bootstrap 95% -30.500480625000456 to 9.41239608627026, Wilcoxon p 0.16015625.
dual_L4_6s, ag 0.35 g, rom_wlock, midspan_drift: n 8, median 11.723556129709946 %, min 1.6420729676128276 %, max 31.976295021113494 %, bootstrap 95% 8.72173707207316 to 27.47315721310525, Wilcoxon p 0.0078125.
dual_L4_6s, ag 0.35 g, rom_wlock, diaphragm_accel_amp: n 8, median -5.3468610632548295 %, min -44.927527934885184 %, max 86.26980326379984 %, bootstrap 95% -41.1771500487468 to 21.092490474225425, Wilcoxon p 0.84375.
dual_L4_6s, ag 0.35 g, rom_wlock, wall_base_shear: n 8, median -13.016914039080831 %, min -58.086488709977694 %, max 56.55282830273454 %, bootstrap 95% -47.13521255211045 to -3.1833599584872143, Wilcoxon p 0.078125.

## Dimensionless law

Chosen law: two_dof_ductility. Rule: higher one-to-one R^2 of median mid-span drift percent error.
R2 0.6844116049263452. RMSE 12.872145252708147 percentage points. Maximum absolute residual 36.278641939159215. n 44.
Appendage R2 -12.319633960285787. Two-DOF CQC R2 0.3974423709346284. Code-spectrum CQC R2 0.18658765905040342. Ductility-adjusted CQC R2 0.6844116049263452.
Analytical Td/Tw crossings of the chosen law, at the median tested alpha:
rigid: rho at -10% 0.32062625877206746, at -20% 0.46432436795214338, at +5% none, at +10% none.
xstrut: rho at -10% none, at -20% none, at +5% none, at +10% none.
wlock: rho at -10% none, at -20% none, at +5% 0.20730640879667725, at +10% 0.28299066603587486.
cracked: rho at -10% none, at -20% none, at +5% 0.21447376184635031, at +10% 0.29255197328724419.
Empirical crossings are in `results/error_law_fit.json` under empirical_thresholds.

## Provenance

The NLTHA engine is `partC_building/wall_frame_nltha.py`. Diaphragm factors are the recorded X-strut error +12.74%, the recorded w-lock error -51.75%, and half of the uncracked S8R stiffness for cracking. Peak wall drift and peak mid-span drift are interstorey drift ratios. On the bare frame the wall-base-shear column is the total base shear. Core strain is the most compressive confined-fiber strain at Gauss point 1 of the plastic-hinge dispBeamColumn. Steel strain is the peak tensile bar strain at that same point.

