#!/usr/bin/env python3
"""LI4DER v2.4 | Offline Iowa planning and AC validation, Python 3.10+.

Install into the environment that already has IBM CPLEX (SciPy >=1.9):
python -m pip install numpy pandas scipy matplotlib scikit-learn networkx OpenDSSDirect.py psutil threadpoolctl
Do not replace the licensed cplex module with the size-limited pip edition.
python LI4DER_v2.4.py --data-dir "path/to/OpenDSS Model" --mode baseline
python LI4DER_v2.4.py --mode sensitivity --season winter --pmax 0.25 --limit 3
python LI4DER_v2.4.py --mode aggregate
python LI4DER_v2.4.py --mode diagnostics --n-scenarios 10
See --help. All modes are local. No manuscript edits. The economic certificate
may skip full sensitivity solves only when a strict technology-wise upper
bound proves the zero investment optimal and the no-DER AC reference passes.
Use --no-economic-screen to force the full solver. --preserve-extremes is
optional; it keeps peak-price and peak-load days without adding scenarios.

Annual input: the four LEGACY CSVs beside Master.dss, each with 8760
aligned values in a single column, optional header, local standard time
starting Jan 1 00:00. No leap day. Price in USD/MWh. Load and renewable
profiles follow V2 scaling with a single annual peak for absolute profiles.
Annual files take priority. Seasonal means are exported for inspection.
K-means selects actual days jointly across all four series. Synthetic
uncertainty and raw-scenario settings do not apply in this mode.

Input folder: Master.dss and all its redirects. Optional seasonal_profiles.csv
(96 rows: season,hour,load,solar,wind,price_usd_mwh; local standard hour 0..23;
load is a nominal-demand multiplier, renewables are AC availability fractions).
Otherwise supply prices.csv (season,hour,price_usd_mwh), or the V1 price
file (one column, 24 prices in USD/MWh), or all four V1 profiles in separate
winter/spring/summer/autumn subfolders. Use 2022 USD. For a single daily
price series the seasonal proxy follows relative regional hourly demand.
The V1 load/solar/wind files in the root are also supported together:
one numeric column each, normalized per unit (values above 10 are taken
as absolute profiles divided by their own daily maximum). They are scaled
by regional seasonal ratios. Explicit seasonal profiles take precedence.
For a reduced robustness study, repeat --mode sensitivity --weights 1 1 1 1
with --zones 2/3/4 or --n-scenarios 5/10, using separate output roots.
Optional marginal_emissions.csv (season,hour,kg_co2_kwh,source), or paired
hourly_generation_mix.csv (season,hour,one MW column per fuel) and
technology_emission_factors.csv (technology,kg_co2_kwh,source).
A test price must be requested explicitly. Never use it as an observation.

Independent PV, wind, storage power and storage energy investments.
Market settlement is 100% of the signed LMP. Public bonuses are nonnegative
and bounded by 30% of positive LMP in total, with four independent weights.
Pmax limits renewable AC nameplate only; storage has separate physical
connection and duration bounds. --fixed-plan is a diagnostic-only CSV
(bus,PV_kw,Wind_kw,BESS_kw,BESS_kwh), not an optimized policy case.
One shared first-stage capacity vector is optimized against all four seasons.
Second-stage dispatch is day/scenario specific. The objective is 25-year
after-tax NPV, using one stationary representative annual cycle. --season
selects only the displayed baseline figures; it never changes the design. AC validation is
a feasibility screen, not an AC optimality proof.

"""

from __future__ import annotations
import argparse, hashlib, io, itertools, json, math, os, time, shutil, platform
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.optimize import milp, linprog, LinearConstraint, Bounds
from scipy.interpolate import griddata
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import psutil
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
import opendssdirect as dss

ROOT = Path(__file__).resolve().parent
DAYS = dict(winter=90, spring=92, summer=92, autumn=91)
WEIGHT_COLUMNS = ["W_Grid", "W_Cap", "W_Spatial", "W_Env"]
BASE = (0.25,) * 4
NAMES = ["Market", "Grid", "Capacity", "Spatial", "Environmental"]
ZONES = ["Central", "Intermediate", "Peripheral"]
VLO, VHI = 0.95, 1.05
ASSET_NAMES = ["PV", "Wind", "BatteryPower", "BatteryEnergy"]
CAP_COLUMNS = ["PV_kw", "Wind_kw", "BESS_kw", "BESS_kwh"]
ETA = 0.95  # User-approved AC-side efficiency per direction; round trip = 0.9025.
SOC_MIN, SOC_MAX = 0.10, 0.90
INVERTER = 1.12
# IEEE Std 1547-2018, Table 8, normal operating performance category B.
# Steady-state only; no dynamic compliance claim. Positive Q injects.
VV_X = [0.92, 0.98, 1.02, 1.08]
VV_Y = [0.44, 0.0, 0.0, -0.44]
VV_ITER = 25
VV_TOL = 0.0002
AC_TOL = 1e-5
CUT_LIMIT = 30
AR = 0.80
HORIZON = 25
WACC = 0.0397
TAX = 0.257
ALPHA = 0.30
OLD_CO2 = 0.286670
ATB = "https://atb.nlr.gov/electricity/2024/"
WIND_REF = "https://docs.nlr.gov/docs/fy24osti/88335.pdf#page=70"
EIA = "https://www.eia.gov/tools/faqs/faq.php?id=74&t=11"
MIX_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2022_"
# Constant real 2022 USD. All values are installed-cost proxies, not vendor quotes.
# PNNL 2024 distributed wind report, section 5.1: 2023 small-wind new projects
# (5 projects, 131.2 kW total). Section 5.3 cites typical distributed-wind O&M.
WIND_COST_REF = "https://www.pnnl.gov/main/publications/external/technical_reports/PNNL-36057.pdf"
CPI_REF = "https://www.bls.gov/cpi/tables/supplemental-files/historical-cpi-u-202403.pdf"
CPI_2022, CPI_2023 = 292.655, 304.702
WIND_CAPEX = 7370.0 * CPI_2022 / CPI_2023
WIND_OM = 35.0  # Section 5.3 cites NREL 2022; treated as a real-2022 proxy.
# REopt Web Tool User Manual, pp. 162-163: residential-scale reference
# (2024 USD): $5926 fixed, $489/kW and $452/kWh. Allocate the fixed cost
# over a representative 20-kW site to preserve a continuous planning LP.
# This is an explicit scale approximation, not a site-specific fixed charge.
BESS_COST_REF = "https://reopt.nrel.gov/tool/reopt-user-manual.pdf#page=162"
BESS_OM_REF = ATB + "commercial_battery_storage"
BESS_REFERENCE_KW = 20.0
REOPT_CPI_RATIO = 1.07  # 2024/2022 factor stated in the REopt manual.
BESS_POWER_CAPEX = (489.0 + 5926.0 / BESS_REFERENCE_KW) / REOPT_CPI_RATIO
BESS_ENERGY_CAPEX = 452.0 / REOPT_CPI_RATIO
# ATB 2024 LFP-dominant stationary LIB proxy: 2.5% of installed capital
# annually, including augmentation to retain rated capacity over 15 years.
BESS_FOM_RATE = 0.025
ASSETS = {
    "PV": (1990.0, 21.0, 30, 1.0),
    "Wind": (WIND_CAPEX, WIND_OM, 25, 1.0),
    "BatteryPower": (BESS_POWER_CAPEX, BESS_POWER_CAPEX * BESS_FOM_RATE, 15, 1.0),
    "BatteryEnergy": (BESS_ENERGY_CAPEX, BESS_ENERGY_CAPEX * BESS_FOM_RATE, 15, 1.0),
}
# Synthetic intraday tests only. The model never silently supplies a price.
LEGACY = [
    "perfil_carga_real.csv",
    "perfil_solar_fixo.csv",
    "perfil_eolico_fixo.csv",
    "perfil_precos_real.csv",
]
FLOW = ["PV", "Wind", "Charge", "Discharge", "SOC"]
# EIA-930 adjusted generation and demand, MW. Full MISO reporting year,
# 8760 hours. UTC hour ending minus 7 h gives CST hour starting.
# Seasonal hourly means. Rebuild with --eia-dir from both six-month files.
REGION = """\
season,hour,coal,gas,nuclear,hydro,solar,wind,other,demand
autumn,0,17787.92308,16536.38462,11047.42857,554.86813,93.14286,12660.23077,930.82418,61531.68132
autumn,1,17380.6044,16157.75824,11052.07692,551.95604,87.89011,12513.59341,924.47253,60555.26374
autumn,2,17249.95604,16053.59341,11054.2967,548.12088,84.6044,12339.74725,924.2967,60161.32967
autumn,3,17420.98901,16599.68132,11060.85714,548.49451,83.02198,12277.91209,933.1978,60575.21978
autumn,4,18008.8022,17939.46154,11068.52747,602.51648,82.41758,12281.57143,947.35165,62231.64835
autumn,5,19242.78022,19720.23077,11073.82418,871.67033,84.18681,12408.65934,974.92308,65347.42857
autumn,6,20610.49451,20761.43956,11075.51648,947.0989,211.87912,12495.43956,998.46154,67921.83516
autumn,7,21404.35165,21307.31868,11074.24176,851.10989,791.92308,12082.46154,1009.13187,69406.24176
autumn,8,22023.21978,22297.13187,11071.23077,827.07692,1370.24176,10977.01099,1002.0,70485.57143
autumn,9,22586.63736,23082.52747,11065.87912,827.01099,1570.6044,10424.42857,1005.04396,71473.65934
autumn,10,22869.37363,23574.7033,11061.42857,823.27473,1608.0,10507.96703,1008.57143,72373.54945
autumn,11,22952.2967,23936.37363,11057.34066,902.74725,1610.02198,10863.89011,1011.38462,73209.0989
autumn,12,22932.05495,24274.0,11054.08791,1026.10989,1598.49451,11246.27473,1011.78022,73969.75824
autumn,13,22883.14286,24503.04396,11052.06593,1130.14286,1581.20879,11573.25275,1018.32967,74433.0
autumn,14,22911.79121,24792.78022,11048.9011,1280.62637,1501.35165,11678.35165,1025.89011,74763.93407
autumn,15,23175.31868,25398.8022,11049.8022,1457.17582,1209.97802,11603.82418,1031.0989,75195.93407
autumn,16,23613.50549,26047.74725,11054.1978,1883.93407,628.63736,11227.42857,1048.7033,75733.7033
autumn,17,24031.34066,26437.24176,11055.98901,1982.0,199.05495,11003.8022,1055.32967,76128.65934
autumn,18,23923.59341,25920.86813,11059.37363,1565.9011,96.54945,11449.15385,1053.73626,75529.34066
autumn,19,23222.18681,24286.1978,11053.83516,982.47253,91.68132,12337.96703,1042.35165,73727.0
autumn,20,22000.0989,22144.37363,11048.94505,735.95604,90.84615,12914.18681,1020.53846,70964.10989
autumn,21,20849.06593,20176.87912,11044.40659,625.69231,89.74725,12997.93407,993.68132,67899.17582
autumn,22,19703.42857,18785.03297,11040.82418,573.95604,90.27473,12976.96703,975.45055,65044.16484
autumn,23,18612.91209,17467.59341,11038.50549,562.7033,96.18681,12866.79121,957.43956,63027.23077
spring,0,18752.09783,15590.48913,8860.95652,1129.72826,1.52174,13079.69565,623.45652,61317.54348
spring,1,18311.32609,15344.09783,8861.91304,1128.88043,1.72826,12983.21739,615.69565,60534.96739
spring,2,18207.11957,15311.70652,8863.54348,1129.21739,1.72826,12934.78261,614.80435,60268.70652
spring,3,18563.41304,15863.94565,8866.04348,1132.25,1.68478,12875.45652,618.92391,60868.76087
spring,4,19221.93478,17348.31522,8871.70652,1235.6087,2.68478,12879.17391,631.47826,62956.81522
spring,5,19973.08696,19164.92391,8875.79348,1683.91304,63.92391,12842.6413,647.82609,66220.75
spring,6,20817.90217,20412.84783,8877.69565,1683.27174,332.5,12755.68478,660.20652,68861.34783
spring,7,21298.56522,21119.96739,8879.01087,1571.98913,710.93478,12449.91304,669.32609,70232.54348
spring,8,21508.53261,21573.80435,8876.31522,1482.0,966.90217,12333.28261,671.03261,71032.67391
spring,9,21589.8913,21880.51087,8874.11957,1388.54348,1101.02174,12386.55435,672.1087,71572.96739
spring,10,21604.25,22049.27174,8874.97826,1344.45652,1172.1413,12529.72826,670.96739,71917.61957
spring,11,21604.69565,22161.92391,8875.79348,1365.42391,1200.97826,12668.40217,668.38043,72213.48913
spring,12,21633.31522,22286.92391,8875.67391,1425.79348,1189.34783,12861.83696,667.48913,72480.6413
spring,13,21629.01087,22243.47826,8872.84783,1458.36957,1154.08696,13017.43478,662.68478,72478.40217
spring,14,21649.18478,22287.77174,8871.84783,1502.6413,1083.3913,13187.13043,663.25,72495.09783
spring,15,21729.36957,22549.21739,8875.11957,1541.1087,982.30435,13263.65217,666.3587,72717.70652
spring,16,21864.16304,22857.07609,8877.52174,1587.25,765.04348,13279.09783,669.25,72934.8587
spring,17,22042.63043,23233.92391,8881.03261,1729.42391,362.91304,13129.52174,670.93478,72952.5
spring,18,22227.94565,23417.28261,8885.41304,1964.05435,65.80435,12849.15217,673.27174,73116.78261
spring,19,22294.13043,23346.19565,8885.47826,1734.3913,4.73913,12835.69565,672.67391,72948.95652
spring,20,21812.32609,21885.66304,8884.38043,1376.47826,2.84783,13022.13043,665.58696,70824.19565
spring,21,21043.77174,19757.36957,8875.91304,1198.6087,2.42391,13142.0,656.03261,67638.55435
spring,22,20262.94565,17943.44565,8862.47826,1168.38043,1.88043,13181.58696,647.21739,64689.16304
spring,23,19495.83696,16495.07609,8855.52174,1147.36957,1.6413,13152.55435,636.78261,62717.33696
summer,0,24544.63043,21382.91304,10732.59783,868.25,15.51087,8690.76087,696.03261,71128.80435
summer,1,23627.86957,20225.94565,10743.67391,869.05435,15.61957,8625.09783,685.31522,69063.34783
summer,2,23161.3587,19545.06522,10753.78261,868.33696,15.68478,8507.13043,683.92391,67866.18478
summer,3,23146.76087,19907.17391,10764.0,866.32609,17.38043,8318.30435,681.26087,67947.11957
summer,4,23796.33696,21012.5,10773.90217,864.75,24.98913,8136.71739,690.18478,69267.82609
summer,5,24886.80435,22103.07609,10781.77174,867.61957,188.3913,7952.91304,702.21739,71135.56522
summer,6,26254.18478,23865.29348,10782.76087,876.34783,735.22826,7340.22826,713.66304,74014.26087
summer,7,27894.6087,26500.23913,10780.04348,886.23913,1222.80435,6262.65217,727.8587,77361.65217
summer,8,29385.30435,29317.40217,10778.91304,902.44565,1452.01087,5879.06522,741.6087,81132.61957
summer,9,30509.18478,32086.57609,10774.45652,974.48913,1577.06522,6272.1087,751.13043,85137.84783
summer,10,31321.11957,34701.3587,10771.08696,1205.84783,1640.26087,6742.79348,757.61957,88841.65217
summer,11,31961.77174,36732.04348,10770.32609,1702.42391,1668.8913,7061.86957,764.17391,92004.79348
summer,12,32470.1087,38135.06522,10769.55435,2235.93478,1656.58696,7333.28261,766.95652,94593.68478
summer,13,32837.25,38998.8913,10767.53261,2663.16304,1612.8587,7517.21739,764.13043,96351.1087
summer,14,33171.98913,39621.73913,10754.72826,2976.86957,1554.1413,7642.82609,773.97826,97488.46739
summer,15,33389.86957,40014.54348,10751.33696,3051.0,1482.45652,7634.42391,780.95652,98120.01087
summer,16,33434.36957,39893.04348,10750.94565,2951.28261,1316.67391,7559.95652,776.72826,97781.44565
summer,17,33351.34783,39245.92391,10752.98913,2626.56522,895.91304,7204.05435,763.91304,96270.70652
summer,18,33118.6087,37979.22826,10752.38043,1979.66304,304.79348,6679.03261,754.56522,93412.15217
summer,19,32570.66304,36278.26087,10744.03261,1353.46739,39.97826,6689.47826,753.38043,90557.83696
summer,20,31313.20652,33331.07609,10744.67391,1004.84783,22.01087,7426.56522,745.66304,87092.83696
summer,21,29760.56522,29350.80435,10740.86957,899.57609,21.09783,8202.67391,735.69565,82345.61957
summer,22,28124.8913,26146.61957,10735.27174,873.65217,18.88043,8538.83696,725.67391,77736.78261
summer,23,26220.17391,23410.21739,10740.17391,865.11957,16.5,8584.54348,711.13043,74037.56522
winter,0,25778.82222,20154.14444,11343.32222,674.0,0.92222,14112.01111,917.21111,72220.81111
winter,1,25303.63333,19903.58889,11349.8,667.6,0.87778,14040.34444,910.68889,71474.05556
winter,2,25119.93333,19865.57778,11351.42222,666.4,0.83333,14000.44444,910.31111,71159.14444
winter,3,25234.47778,20038.55556,11354.22222,667.37778,0.81111,13932.6,917.54444,71262.97778
winter,4,25749.22222,20717.02222,11357.05556,697.34444,0.8,13905.55556,924.23333,72275.8
winter,5,26670.76667,22308.43333,11358.67778,1005.32222,0.73333,13800.23333,945.37778,74938.62222
winter,6,27935.82222,24275.73333,11359.74444,1543.52222,1.16667,13732.94444,981.76667,78817.74444
winter,7,29120.86667,25405.13333,11360.15556,1518.45556,62.8,13637.13333,1006.44444,81188.98889
winter,8,29435.75556,25307.83333,11360.98889,1279.03333,377.71111,13367.25556,1004.66667,81469.58889
winter,9,29474.8,24964.41111,11357.64444,1116.08889,681.35556,12787.6,993.48889,80921.28889
winter,10,29476.97778,24519.16667,11356.46667,977.02222,807.88889,12233.62222,979.68889,80044.05556
winter,11,29306.34444,23897.25556,11354.71111,848.22222,842.65556,11992.02222,967.91111,78985.23333
winter,12,29040.17778,23178.66667,11346.13333,793.97778,848.31111,11986.0,954.88889,77986.56667
winter,13,28733.6,22573.81111,11338.73333,765.06667,834.71111,12121.73333,943.87778,77128.95556
winter,14,28392.06667,22237.72222,11339.1,769.74444,770.35556,12292.43333,937.55556,76405.22222
winter,15,28298.14444,22501.33333,11341.94444,854.65556,556.02222,12472.81111,943.83333,76394.65556
winter,16,28650.24444,23484.13333,11338.48889,1406.92222,192.31111,12589.04444,961.28889,77964.42222
winter,17,29530.85556,24708.33333,11336.58889,1765.88889,17.07778,12894.74444,984.42222,80630.96667
winter,18,30015.77778,25007.05556,11335.07778,1532.58889,1.83333,13430.08889,996.06667,81640.71111
winter,19,29839.71111,24426.87778,11337.64444,1190.48889,1.34444,13902.6,987.68889,80956.28889
winter,20,29376.77778,23668.21111,11338.46667,960.4,1.36667,14204.83333,975.53333,79718.83333
winter,21,28508.88889,22721.16667,11325.68889,813.32222,1.06667,14300.07778,960.47778,77689.61111
winter,22,27415.04444,21784.67778,11318.72222,746.81111,1.06667,14185.71111,943.04444,75223.32222
winter,23,26506.85556,20830.64444,11329.73333,691.84444,1.02222,14119.1,920.87778,73395.17778
"""
ARTICLE_CSV = {
    "bess": "graf_bess_soc_20260224_115012.csv",
    "mix": "graf_geracao_mix_20260224_115012.csv",
    "load": "graf_carga_preco_20260224_115012.csv",
    "voltage": "graf_voltage_range_20260224_115012.csv",
    "revenue": "graf_receitas_20260224_115012.csv",
}
# Metric, x-axis, y-axis, published presentation, label.
# These axes, the contour/surface distinction, and labels were read from the PDF.
# Note: Despite the filename, the published ROI graph is described as absolute
# ROI in the article; choose the raw ROI by default, configurable below.
SURFACES = {
    "GLOBAL_PERFORMANCE_INDEX": (
        "GLOBAL_PERFORMANCE_INDEX",
        "W_Spatial",
        "W_Env",
        "surface",
        "Global Performance Index",
    ),
    "Score_ROI_25y_Pct": ("ROI_25y_Pct", "W_Grid", "W_Cap", "surface", "ROI"),
    "Total_Revenue_Daily": ("Total_Revenue_Daily", "W_Grid", "W_Cap", "surface", "Daily Revenue"),
    "Score_Windfall_Profit_Index": (
        "Score_Windfall_Profit_Index",
        "W_Grid",
        "W_Cap",
        "contour",
        "Windfall Index",
    ),
    "Score_Revenue_Volatility": (
        "Score_Revenue_Volatility",
        "W_Spatial",
        "W_Grid",
        "surface",
        "Revenue Volatility",
    ),
    "Score_Grid_Congestion_Max_Pct": (
        "Score_Grid_Congestion_Max_Pct",
        "W_Spatial",
        "W_Env",
        "contour",
        "Max Congestion",
    ),
    "Score_Tech_Losses_Total_kWh": (
        "Score_Tech_Losses_Total_kWh",
        "W_Cap",
        "W_Grid",
        "contour",
        "Network Losses",
    ),
    "Score_Voltage_Deviation_Avg": (
        "Score_Voltage_Deviation_Avg",
        "W_Spatial",
        "W_Grid",
        "contour",
        "Voltage Deviation",
    ),
    "Score_Revenue_Disparity_Ratio": (
        "Score_Revenue_Disparity_Ratio",
        "W_Spatial",
        "W_Env",
        "surface",
        "Revenue Disparity Ratio",
    ),
    "Score_Spatial_Equity_Pct": (
        "Score_Spatial_Equity_Pct",
        "W_Spatial",
        "W_Grid",
        "surface",
        "Zonal Capacity Share",
    ),
    "Score_Incentivized_Carbon_Cost": (
        "Score_Incentivized_Carbon_Cost",
        "W_Env",
        "W_Grid",
        "surface",
        "Carbon Abatement Cost",
    ),
    "Score_Subsidy_Intensity": (
        "Score_Subsidy_Intensity",
        "W_Grid",
        "W_Cap",
        "surface",
        "Subsidy Intensity",
    ),
    "Score_Private_Investment_Leverage": (
        "Score_Private_Investment_Leverage",
        "W_Spatial",
        "W_Env",
        "contour",
        "Leverage Ratio",
    ),
    "Score_Incentive_Gini": (
        "Score_Incentive_Gini",
        "W_Grid",
        "W_Env",
        "contour",
        "Incentive Gini Coefficient",
    ),
}
WEIGHT_LABELS = {"W_Grid": "W Grid", "W_Cap": "W Cap", "W_Spatial": "W Spatial", "W_Env": "W Env"}
TABLE5_ORDER = [
    ("GLOBAL_PERFORMANCE_INDEX", "GPI"),
    ("Total_Capex", r"CAPEX (\$)"),
    ("Total_Revenue_Daily", r"Daily Revenue (\$)"),
    ("ROI_25y_Pct", r"ROI (\%)"),
    ("LCOE_USD_kWh", r"LCOE (\$/kWh)"),
    ("Windfall_Profit_Index", "Windfall Index"),
    ("Revenue_Volatility", r"Revenue Volatility (USD)"),
    ("Grid_Congestion_Max_Pct", r"Max Congestion (\%)"),
    ("Tech_Losses_Total_kWh", r"Network Losses (kWh)"),
    ("Voltage_Deviation_Avg", "Voltage Deviation (p.u.)"),
    ("Self_Sufficiency_Pct", r"Self-Sufficiency (\%)"),
    ("Peak_Coincidence_Pct", r"Peak Coincidence (\%)"),
    ("Spatial_Equity_Pct", r"Electrical Vulnerability Allocation (\%)"),
    ("CO2_Avoided_Tons_Year", r"CO$_2$ Avoided (tCO$_2$/yr)"),
    ("Subsidy_Intensity", r"Subsidy Intensity (\$/MWh)"),
    ("Incentivized_Carbon_Cost", r"Carbon Abatement Cost (\$/tCO$_2$)"),
    ("Private_Investment_Leverage", "Leverage Ratio"),
    ("Revenue_Disparity_Ratio", "Zonal Revenue Parity"),
    ("Incentive_Gini", "Incentive Gini Coefficient"),
]


def atomic_text(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def atomic_csv(df, path, *, decimals=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    df.to_csv(tmp, index=False, float_format=(f"%.{decimals}f" if decimals is not None else None))
    tmp.replace(path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def case_id(weights):
    # Weight grids are powers of 2 rounded to 4 decimals, like dashboard_batch.py.
    return "G{:05d}_C{:05d}_S{:05d}_E{:05d}".format(*(round(float(v) * 10000) for v in weights))


def save_plot(fig, path, dpi=300, tight=True, vector=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        path,
        dpi=dpi,
        facecolor="white",
        bbox_inches="tight" if tight else None,
        pad_inches=0.03 if tight else 0.1,
    )
    if vector:
        for ext in (".pdf", ".svg"):
            fig.savefig(
                path.with_suffix(ext),
                facecolor="white",
                bbox_inches="tight" if tight else None,
                pad_inches=0.03,
            )
    plt.close(fig)


METRICS = [k for k, _ in TABLE5_ORDER[1:]]
MAXIMIZE = {
    "Total_Revenue_Daily",
    "ROI_25y_Pct",
    "Self_Sufficiency_Pct",
    "Peak_Coincidence_Pct",
    "Spatial_Equity_Pct",
    "CO2_Avoided_Tons_Year",
    "Private_Investment_Leverage",
    "Revenue_Disparity_Ratio",
}


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        return clean(x.item())
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def write_json(path, data):
    atomic_text(path, json.dumps(clean(data), indent=2, allow_nan=False, default=str) + "\n")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def csv(out, name, rows, cols=None):
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows, columns=cols)
    atomic_csv(df, out / (name + ".csv"))


def ratio(a, b):
    return a / b if b > 1e-9 else np.nan


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(obj):
    return hashlib.sha256(json.dumps(clean(obj), sort_keys=True, default=str).encode()).hexdigest()


def reference(out):
    params = []

    def add(key, value, unit, src, why):
        params.append(
            dict(
                parameter=key,
                value=value,
                unit=unit,
                source=src,
                assumption=why,
                currency="USD",
                price_year=2022,
            )
        )

    for n, (cap, om, life, r) in ASSETS.items():
        if n == "PV":
            cap_src = om_src = life_src = ATB + "commercial_pv"
            note = "Unchanged commercial 2022 DC cost proxy; unity DC/AC sizing assumed"
        elif n == "Wind":
            cap_src = om_src = WIND_COST_REF
            life_src = WIND_REF
            note = ("Small wind sample (2023): 7370 USD/kW converted with BLS CPI-U "
                    "292.655/304.702; O&M 35 USD/kW-year from section 5.3, "
                    "treated as a 2022-real proxy; continuous linear scale approximation")
        else:
            cap_src = BESS_COST_REF
            om_src = life_src = BESS_OM_REF
            note = ("Small-scale stationary lithium-ion proxy (LFP assumption); REopt "
                    "residential reference fixed 5926 USD allocated over 20 kW, "
                    "489 USD/kW and 452 USD/kWh divided by 1.07; "
                    "ATB FOM includes augmentation, 15-year rated life; no vendor quote")
        u = "kWh" if n == "BatteryEnergy" else "kW"
        for suffix, v, unit, src in [
            ("CAPEX", cap, "USD/" + u, cap_src),
            ("O&M", om, "USD/" + u + "/yr", om_src),
            ("life", life, "years", life_src),
            ("unit_basis", r, u, "Independent capacity variable"),
        ]:
            add(n + "_" + suffix, v, unit, src, note)
    add("WACC", WACC, "real after-tax fraction", WIND_REF, "Common proxy across the portfolio")
    add(
        "tax",
        TAX,
        "fraction",
        WIND_REF,
        "Symmetric tax treatment with immediate tax capacity and straight-line depreciation",
    )
    add(
        "alpha",
        ALPHA,
        "fraction of LMP",
        "V1 policy setting",
        "Maximum aggregate public bonus fraction of positive LMP, not a tariff",
    )
    add("wind_CPI_2022", CPI_2022, "index", CPI_REF, "Annual CPI-U")
    add("wind_CPI_2023", CPI_2023, "index", CPI_REF, "Annual CPI-U")
    add("BESS_reference_size", BESS_REFERENCE_KW, "kW", "Model assumption",
        "Linear allocation of REopt residential fixed cost; no binary site entry fee")
    add("REopt_CPI_ratio", REOPT_CPI_RATIO, "ratio", BESS_COST_REF, "2024/2022 conversion")
    add("BESS_FOM_rate", BESS_FOM_RATE, "fraction/year", BESS_OM_REF,
        "Includes augmentation; applied to installed capital")
    add("BESS_chemistry", "LFP", "chemistry", BESS_OM_REF,
        "Model technology assumption; REopt cost is a generic LIB benchmark")
    add("charge_efficiency", ETA, "fraction", "User-approved assumption", "AC-side")
    add("discharge_efficiency", ETA, "fraction", "User-approved assumption", "AC-side")
    add("round_trip", ETA**2, "fraction", "Derived from user-approved efficiencies",
        "95 percent per direction, not the ATB 85 percent reference")
    csv(out, "parameter_references", params)
    write_json(
        out / "financial_parameters.json",
        dict(
            parameters=params,
            horizon=HORIZON,
            days=DAYS,
            capital="private",
            subsidies="hypothetical public fund",
        ),
    )


def capital(r=WACC):
    """Per-unit streams, ordered by ASSET_NAMES; no imposed technology mix."""
    t = np.arange(HORIZON + 1)
    inv, dep, res = np.zeros((3, 4, len(t)))
    om = np.zeros(4)
    for i, (cap, fixed, life, _) in enumerate(ASSETS.values()):
        inv[i, :HORIZON:life] = cap
        res[i, -1] = cap * ((-HORIZON) % life) / life
        dep[i, 1:] = cap / life
        om[i] = fixed
    disc = (1 + r) ** (-t.astype(float))
    cost = (inv - res - dep * TAX) @ disc / (disc[1:].sum() * (1 - TAX) * 365)
    return inv, dep, res, om, disc, cost


def npv_scale():
    """Convert an equivalent pre-tax daily margin into after-tax lifetime NPV."""
    return 365 * (1 - TAX) * capital()[4][1:].sum()


def nameplate(cap):
    return np.asarray(cap)[:3].sum(axis=0)


def normalized_nonnegative(x):
    x = np.maximum(np.asarray(x, dtype=float), 0)
    return x / max(float(x.max()), 1e-12)


def scenario_quality(a, sets, out):
    if a.history is None:
        return
    records = []
    for season, df in sets.items():
        hist = a.history[a.history.season == season]
        for col, key, factor in [("load","load",1),("solar","solar",1),
                                 ("wind","wind",1),("price_usd_mwh","price",1000)]:
            full = hist[col].to_numpy()
            selected = df[key].to_numpy() * factor
            mean = float(np.average(selected, weights=df.prob))
            records.append([season,col,full.mean(),mean,mean-full.mean(),full.min(),
                            selected.min(),full.max(),selected.max()])
        for tech in ("solar","wind"):
            full = hist[tech] * hist.price_usd_mwh
            sel = df[tech] * df.price * 1000
            mean = np.average(sel,weights=df.prob)
            records.append([season,tech+"_price_product",full.mean(),mean,mean-full.mean(),
                            full.min(),sel.min(),full.max(),sel.max()])
    csv(out,"scenario_representativeness",records,
        ["season","metric","historical_mean","representative_mean","mean_error",
         "historical_min","representative_min","historical_max","representative_max"])


def regional(folder):
    if not folder:
        return pd.read_csv(io.StringIO(REGION))
    frames = []
    for half in ("Jan_Jun", "Jul_Dec"):
        f = Path(folder) / (MIX_URL.split("/")[-1] + half + ".csv")
        for part in pd.read_csv(f, chunksize=30000, low_memory=False):
            frames.append(part[part["Balancing Authority"] == "MISO"])
    m = pd.concat(frames, ignore_index=True)
    t = pd.to_datetime(m["UTC Time at End of Hour"], format="%m/%d/%Y %I:%M:%S %p") - pd.Timedelta(
        hours=7
    )
    check(len(t) == t.nunique() == 8760, "Expected 8760 MISO hours")
    keys = [
        "Coal",
        "Natural Gas",
        "Nuclear",
        "Hydropower and Pumped Storage",
        "Solar",
        "Wind",
        "Other Fuel Sources",
    ]
    f = m[
        ["Net Generation (MW) from " + x + " (Adjusted)" for x in keys] + ["Demand (MW) (Adjusted)"]
    ].copy()
    f.columns = ["coal", "gas", "nuclear", "hydro", "solar", "wind", "other", "demand"]
    f["season"] = np.array(list(DAYS))[(t.dt.month % 12) // 3]
    f["hour"] = t.dt.hour
    return f.groupby(["season", "hour"]).mean().round(5).reset_index()


INDEX = pd.MultiIndex.from_product([list(DAYS), range(24)], names=["season", "hour"])


def ordered(df):
    df = df.copy()
    df["season"] = df.season.str.lower()
    check(
        len(df) == 96 and not df.duplicated(["season", "hour"]).any(),
        "Expected four complete days, hours 0..23",
    )
    df = df.set_index(["season", "hour"]).reindex(INDEX)
    check(not df.isna().any().any(), "Incomplete seasonal data")
    return df


def series24(path):
    v = pd.read_csv(path, header=None)
    check(v.shape[1] == 1, f"{path}: expected one column")
    a = pd.to_numeric(v.iloc[:, 0], errors="coerce").values
    if len(a) == 25 and np.isnan(a[0]):
        a = a[1:]
    check(len(a) == 24 and np.isfinite(a).all(), f"{path}: expected 24 numbers")
    return a


def annual_inputs(root, keys, out):
    """Read four aligned local-time series without editing the original files."""
    paths = [root / f for f in LEGACY]
    if not all(f.is_file() for f in paths):
        return None
    if all(len(f.read_bytes().splitlines()) < 100 for f in paths):
        return None
    values, audit = {}, []
    for key, path in zip(keys, paths):
        raw = pd.read_csv(path, header=None, encoding="utf-8-sig", skip_blank_lines=False,
                          dtype=str, keep_default_na=False)
        check(raw.shape[1] == 1, f"{path.name}: expected one numeric column, decimal point")
        column = raw.iloc[:, 0].str.strip()
        if len(column) == 8761 and (column.iloc[0] == "0" or pd.isna(pd.to_numeric(column.iloc[0], errors="coerce"))):
            check(bool(column.iloc[0]), f"{path.name}: empty first row")
            column = column.iloc[1:]
        check(len(column) == 8760, f"{path.name}: expected 8760 hourly values, found {len(column)}")
        x = pd.to_numeric(column, errors="coerce").to_numpy(dtype=float)
        check(np.isfinite(x).all(), f"{path.name}: missing or invalid hourly value")
        divisor = 1.0
        if key != "price_usd_mwh":
            check(x.min() >= 0, f"{path.name}: negative profile value")
            # Retain V2's absolute-profile convention, using one peak for the year.
            if x.max() > 10:
                divisor = float(x.max())
            check(x.max() / divisor <= (3 if key == "load" else 1),
                  f"{path.name}: check per-unit scale")
        values[key] = x / divisor
        audit.append([path.name, sha256_file(path), x.min(), x.max(), divisor])
    csv(out, "annual_profile_audit", audit, ["file", "sha256", "min", "max", "divisor"])
    # Calendar template only. Row 1 starts Jan 1 at 00:00, no DST or leap day.
    ts = pd.date_range("2001-01-01", periods=8760, freq="h")
    frame = pd.DataFrame(values)
    frame["season"] = np.array(list(DAYS))[(ts.month % 12) // 3]
    frame["hour"] = ts.hour
    frame["day"] = ts.dayofyear
    return frame


def historical_scenarios(a, p, out):
    """Cluster joint daily observations. Prices and power always use the same day."""
    cols = ["load", "solar", "wind", "price_usd_mwh"]
    sets, stats, probabilities, assignments = {}, {}, [], []
    fig, axes = plt.subplots(4, 4, figsize=(13, 8), sharex=True)
    for i, (s, count) in enumerate(DAYS.items()):
        part = a.history.loc[a.history.season == s]
        days = part.day.to_numpy()[::24]
        x = part[cols].to_numpy().reshape(count, 24, 4)
        # Equalize feature scales across technologies and USD/MWh.
        u = StandardScaler().fit_transform(x.reshape(-1, 4)).reshape(count, 96)
        check(a.n_scenarios <= len(np.unique(u, axis=0)),
              f"{s}: too few distinct days. Reduce --n-scenarios.")
        extreme = []
        if a.preserve_extremes:
            check(a.n_scenarios >= 3, "--preserve-extremes requires at least 3 scenarios")
            extreme = list(dict.fromkeys([int(x[:,:,0].max(axis=1).argmax()),
                                          int(x[:,:,3].max(axis=1).argmax())]))
        pool = np.array([j for j in range(count) if j not in extreme])
        k_cluster = a.n_scenarios - len(extreme)
        km = KMeans(n_clusters=k_cluster, n_init=10, random_state=a.seed + i).fit(u[pool])
        clusters = [(np.array([k]), k) for k in extreme]
        for j, center in enumerate(km.cluster_centers_):
            idx = pool[km.labels_ == j]
            check(len(idx) > 0, f"{s}: empty cluster. Reduce --n-scenarios.")
            k = idx[np.argmin(np.linalg.norm(u[idx] - center, axis=1))]
            clusters.append((idx,k))
        data = []
        for j,(idx,k) in enumerate(clusters):
            prob = len(idx) / count
            probabilities.append([s, j, prob, len(idx), k, days[k]])
            assignments.extend([s, days[m], j, days[k]] for m in idx)
            for t, (load, pv, wind, price) in enumerate(x[k]):
                data.append([j, t, prob, load, pv, wind, price / 1000, p.loc[(s, t), "carbon"]])
            for f in range(4):
                axes[i, f].plot(x[k, :, f], lw=1, label=f"{prob:.1%}")
        axes[i, 0].set_ylabel(s.title())
        df = pd.DataFrame(data, columns=["scenario", "hour", "prob", "load", "solar",
                                         "wind", "price", "carbon"])
        sets[s] = df
        stats[s] = dict(days=count, inertia=km.inertia_, seed=a.seed+i,
                        probability_sum=df.prob.sum()/24)
    for ax, label in zip(axes[0], ["Load (p.u.)", "PV (p.u.)", "Wind (p.u.)", "Price (USD/MWh)"]):
        ax.set_title(label)
    csv(out, "stochastic_scenarios", pd.concat([v.assign(season=s) for s, v in sets.items()]))
    csv(out, "scenario_probabilities", probabilities,
        ["season", "scenario", "probability", "members", "representative_index", "day_of_year"])
    csv(out, "historical_day_clusters", assignments,
        ["season", "day_of_year", "scenario", "representative_day_of_year"])
    write_json(out / "scenario_statistics.json",
               dict(clusters=stats, raw=DAYS, probability="Cluster days / observed season days"))
    fig.tight_layout()
    save_plot(fig, out / "representative_profiles.png", 150)
    return sets


def profiles(a, out):
    root = a.data_dir
    reg = ordered(regional(a.eia_dir))
    mix = reg.drop(columns="demand")
    # Direct fossil CO2 only. Other fuel is assigned the gas factor as a proxy.
    factors = pd.DataFrame(
        [
            (n, lb * 0.45359237, EIA if n != "other" else "Gas proxy: " + EIA)
            for n, lb in zip(mix, [2.31, 0.96, 0, 0, 0, 0, 0.96])
        ],
        columns=["technology", "kg_co2_kwh", "source"],
    )
    if any(
        (root / f).exists() for f in ("hourly_generation_mix.csv", "technology_emission_factors.csv")
    ):
        mix = ordered(pd.read_csv(root / "hourly_generation_mix.csv"))
        factors = pd.read_csv(root / "technology_emission_factors.csv")
    check(
        factors.source.notna().all() and not factors.technology.duplicated().any(),
        "Check factor references",
    )
    ef = factors.set_index("technology").kg_co2_kwh.loc[mix.columns]
    check(
        np.isfinite(mix.values).all()
        and np.isfinite(ef).all()
        and (ef >= 0).all()
        and (mix.values >= 0).all()
        and (mix.sum(axis=1) > 0).all(),
        "Invalid generation mix",
    )
    avg = (mix @ ef) / mix.sum(axis=1)
    carbon = pd.DataFrame(dict(average_kg_kwh=avg, kg_co2_kwh=avg, method="average"))
    if (root / "marginal_emissions.csv").exists():
        f = ordered(pd.read_csv(root / "marginal_emissions.csv"))
        carbon["kg_co2_kwh"] = f.kg_co2_kwh
        carbon["source"] = f.source
        carbon["method"] = "marginal"
    check(np.isfinite(carbon.kg_co2_kwh).all() and (carbon.kg_co2_kwh>=0).all(), "Invalid carbon intensity")
    csv(out, "technology_emission_factors", factors)
    csv(out, "hourly_generation_mix", mix.reset_index())
    csv(out, "seasonal_carbon_intensity", carbon.reset_index())
    p = pd.DataFrame(index=INDEX)
    keys = ["load", "solar", "wind", "price_usd_mwh"]
    a.history = annual_inputs(root, keys, out)
    if a.history is not None:
        p = a.history.groupby(["season", "hour"])[keys].mean().reindex(INDEX)
        source = "8760 aligned hours. Joint historical days, no synthetic perturbation."
    elif (root / "seasonal_profiles.csv").exists():
        p = ordered(pd.read_csv(root / "seasonal_profiles.csv"))[keys]
        source = "User seasonal profiles"
    elif any((root / s / LEGACY[0]).exists() for s in DAYS):
        for name, key in zip(LEGACY, keys):
            p[key] = np.concatenate([series24(root / s / name) for s in DAYS])
        source = "User seasonal V1 files"
    else:
        # Regional generation / observed annual peak is a shape proxy, not a
        # measured local capacity factor. Remove night reporting offsets for PV.
        h = INDEX.get_level_values("hour")
        p["load"] = reg.demand / 116392
        p["solar"] = np.where((h >= 5) & (h <= 18), reg.solar / 2387, 0)
        p["wind"] = reg.wind / 24483
        source = "MISO regional shapes, 2022 observed peak normalization. "
        if all((root / f).exists() for f in LEGACY[:3]):
            # Preserve the user's daily reference shapes. A regional ratio rescales
            # each season. Do not renormalize the same profile inside OpenDSS.
            for name, key, regional_key in zip(LEGACY[:3], keys[:3], ["demand", "solar", "wind"]):
                base = series24(root / name).astype(float)
                check(min(base) >= 0, "Negative reference profile: " + name)
                if base.max() > 10:
                    base /= base.max()
                check(base.max() <= (3 if key == "load" else 1), "Check per-unit scale: " + name)
                ratio_by_hour = reg[regional_key] / reg[regional_key].groupby(level=1).transform(
                    "mean"
                ).replace(0, np.nan)
                values = np.tile(base, 4) * ratio_by_hour.fillna(0).values
                if key == "solar":
                    values[(h < 5) | (h > 18)] = 0
                p[key] = values if key == "load" else np.minimum(1.0, values)
            source = "V1 reference days scaled by MISO seasonal / four-season mean at each hour (synthetic). "
        elif any((root / f).exists() for f in LEGACY[:3]):
            raise ValueError(
                "Incomplete V1 load, wind and solar set. Supply all three or use seasonal_profiles.csv."
            )
        if (root / "prices.csv").exists():
            p["price_usd_mwh"] = ordered(pd.read_csv(root / "prices.csv")).price_usd_mwh
            source += "User seasonal prices"
        elif (root / LEGACY[3]).exists():
            p["price_usd_mwh"] = (
                np.tile(series24(root / LEGACY[3]), 4)
                * reg.demand
                / reg.demand.groupby(level=1).transform("mean")
            )
            source += (
                "Synthetic seasonal price scaling of V1 price by relative demand at the same hour"
            )
        elif a.test_price is not None:
            p["price_usd_mwh"] = a.test_price * reg.demand / reg.demand.mean()
            source += "TEST ONLY: synthetic price proportional to demand"
        else:
            raise FileNotFoundError(
                "Supply seasonal_profiles.csv, prices.csv, or "
                + LEGACY[3]
                + ". For diagnostics only use --test-price 50."
            )
    check(
        np.isfinite(p.values).all()
        and p.load.min() >= 0
        and p.load.max() <= 3
        and p[["solar", "wind"]].min().min() >= 0
        and p[["solar", "wind"]].max().max() <= 1,
        "Check load units and per-unit availability",
    )
    hindex = p.index.get_level_values(1)
    check(
        (p.loc[hindex < 4, "solar"] == 0).all() and (p.loc[hindex >= 21, "solar"] == 0).all(),
        "Nonzero solar generation at night",
    )
    p["carbon"] = carbon.kg_co2_kwh
    csv(out, "seasonal_profiles", p.reset_index())
    write_json(
        out / "profile_sources.json",
        dict(
            source=source,
            regional_urls=[MIX_URL + x + ".csv" for x in ("Jan_Jun", "Jul_Dec")],
            time="CST hour starting",
            other="Gas proxy in embedded dataset",
            data="Regional estimates, not feeder measurements",
            carbon=carbon.method.iloc[0],
        ),
    )
    print(source, flush=True)
    return p


def scenarios(a, p, out):
    if getattr(a, "history", None) is not None:
        sets = historical_scenarios(a, p, out)
        scenario_quality(a, sets, out)
        return sets
    sets = {}
    rows = []
    probs = []
    info = {}
    fig, axes = plt.subplots(4, 3, figsize=(11, 8), sharex=True)
    for i, s in enumerate(DAYS):
        day = p.loc[s]
        base = day[["load", "solar", "wind"]].values
        rng = np.random.default_rng(a.seed + i)
        z = rng.normal(size=(a.raw_scenarios, 24, 3))
        for t in range(1, 24):
            z[:, t] = AR * z[:, t - 1] + math.sqrt(1 - AR**2) * z[:, t]
        x = np.maximum(0, base * (1 + z * a.sigma))
        x[:, :, 1:] = np.minimum(1, x[:, :, 1:])
        u = (x / np.maximum(base.max(axis=0), 1e-8)).reshape(len(x), -1)
        km = KMeans(n_clusters=a.n_scenarios, n_init=10, random_state=a.seed + i).fit(u)
        data = []
        for j, c in enumerate(km.cluster_centers_):
            idx = np.where(km.labels_ == j)[0]
            check(len(idx) > 0, "Empty cluster. Reduce --n-scenarios or check profile variation.")
            k = idx[np.argmin(np.linalg.norm(u[idx] - c, axis=1))]
            prob = len(idx) / len(x)
            probs.append([s, j, prob, len(idx), k])
            for t, (l, pv, w) in enumerate(x[k]):
                data.append(
                    [j, t, prob, l, pv, w, day.price_usd_mwh.iloc[t] / 1000, day.carbon.iloc[t]]
                )
            for f in range(3):
                axes[i, f].plot(x[k, :, f], lw=1, label=f"{prob:.1%}")
        for f, title in enumerate(["Load", "PV", "Wind"]):
            if i == 0:
                axes[i, f].set_title(title + " (p.u.)")
            axes[i, 0].set_ylabel(s.title())
        df = pd.DataFrame(
            data, columns=["scenario", "hour", "prob", "load", "solar", "wind", "price", "carbon"]
        )
        sets[s] = df
        rows.append(df.assign(season=s))
        info[s] = dict(inertia=km.inertia_, seed=a.seed + i, probability_sum=df.prob.sum() / 24)
    csv(out, "stochastic_scenarios", pd.concat(rows))
    csv(
        out,
        "scenario_probabilities",
        probs,
        ["season", "scenario", "probability", "members", "representative_index"],
    )
    write_json(
        out / "scenario_statistics.json",
        dict(
            clusters=info,
            raw=a.raw_scenarios,
            ar=AR,
            sigma=a.sigma,
            probability="Synthetic cluster frequency",
        ),
    )
    fig.tight_layout()
    save_plot(fig, out / "representative_profiles.png", 150)
    return sets


# ----------------------- Iowa circuit and phase paths -----------------------
C = dss.Circuit
E = dss.CktElement
S = dss.Solution


def compile_grid(master):
    cwd = os.getcwd()
    try:
        dss.Basic.AllowChangeDir(False)
        dss.Text.Command("compile [" + str(master) + "]")
        dss.Text.Command(
            "set mode=snapshot controlmode=static maxcontroliter=100 maxiterations=100 tolerance=0.0000001"
        )
        S.Solve()
        check(S.Converged(), "OpenDSS snapshot failed")
    finally:
        os.chdir(cwd)


def network(a, out):
    master = a.data_dir / "Master.dss"
    compile_grid(master)
    check(
        dss.Vsources.Count() == 1
        and not (dss.Generators.Count() + dss.PVsystems.Count() + dss.Storages.Count()),
        "Expected a single source and a passive Iowa circuit",
    )
    dss.Vsources.First()
    root = E.BusNames()[0].split(".")[0]
    buses = C.AllBusNames()
    names = C.AllNodeNames()
    nodes = [n for n in names if int(n.split(".")[-1]) in (1, 2, 3)]
    ix = {n: i for i, n in enumerate(nodes)}
    vi = np.array([names.index(n) for n in nodes])
    phases = {}
    kv = {}
    xy = {}
    g = nx.Graph()
    g.add_nodes_from(buses)
    for b in buses:
        C.SetActiveBus(b)
        kv[b] = dss.Bus.kVBase()
        phases[b] = [b + "." + str(i) for i in dss.Bus.Nodes() if 1 <= i <= 3]
        xy[b] = (dss.Bus.X(), dss.Bus.Y())
        check(kv[b] > 0 and phases[b], f"Invalid voltage base or phase list: {b}")
    loads = {}
    for n in dss.Loads.AllNames():
        dss.Loads.Name(n)
        if E.Enabled():
            loads[n] = (E.BusNames()[0].split(".")[0], dss.Loads.kW(), dss.Loads.kvar())
    nominal = sum(v[1] for v in loads.values())
    branches = []
    parent = {}
    meters = []
    edges = []
    for typ, obj in [("Line", dss.Lines), ("Transformer", dss.Transformers)]:
        for n in obj.AllNames():
            obj.Name(n)
            if not E.Enabled() or E.IsOpen(1, 0):
                continue
            ends = E.BusNames()
            u, v = [b.split(".")[0] for b in ends[:2]]
            if u == v:
                continue  # Iowa normally open ties lead to unused terminals 4..6
            count = E.NumPhases()
            nc = E.NumConductors()
            order = E.NodeOrder()
            span = 1
            if typ == "Line":
                # Diagonal phase impedance; mutual effects remain in the AC reference.
                r = (
                    np.diag(np.array(obj.RMatrix()).reshape(count, count))
                    * obj.Length()
                    / (1000 * kv[u] ** 2)
                )
                x = (
                    np.diag(np.array(obj.XMatrix()).reshape(count, count))
                    * obj.Length()
                    / (1000 * kv[u] ** 2)
                )
                amps = E.NormalAmps()
                rating = amps * kv[u]
                tap = 1.0
            else:
                obj.Wdg(1)
                rated = obj.kVA()
                res = obj.R()
                t1 = obj.Tap()
                k1 = obj.kV()
                obj.Wdg(2)
                tap = obj.Tap() / t1
                k2 = obj.kV()
                span = obj.NumWindings() - 1
                check(
                    span == 1 or (span == 2 and ends[2].split(".")[0] == v and count == 1),
                    "Unsupported transformer " + n,
                )
                rating = rated / count
                # Equivalent series arm of a symmetric center-tapped unit.
                rr = res + obj.R()
                xx = obj.Xhl()
                if span == 2:
                    rr -= obj.R() / 2
                    xx -= obj.Xlt() / 4
                r = np.full(count, rr * 0.01 / rating)
                x = np.full(count, xx * 0.01 / rating)
                amps = rating / kv[u]
                tap *= k2 / k1 * kv[u] / kv[v]
            check(rating > 0, "Missing rating for " + n)
            start = len(branches)
            for j in range(count):
                src = u + "." + str(order[j])
                dest = [v + "." + str(order[nc + j])] if span == 1 else phases[v]
                bi = len(branches)
                for target in dest:
                    check(
                        target in ix and src in ix and target not in parent,
                        "Non-radial or reversed phase path " + target,
                    )
                    parent[target] = (src, bi)
                branches.append(
                    dict(
                        element=typ + "." + n,
                        phase=order[j],
                        upstream=u,
                        downstream=v,
                        r=r[j],
                        x=x[j],
                        tap_pu=tap,
                        limit_kva=rating,
                        amps=amps,
                    )
                )
            meters.append((typ + "." + n, start, count, nc, typ == "Line", amps))
            g.add_edge(u, v, z=float(np.hypot(r, x).mean()))
    check(
        nx.is_tree(g) and len(parent) == len(nodes) - len(phases[root]),
        "Disconnected or meshed feeder: review connections and open switches",
    )
    sites = [b for b in buses if b not in {root, "bus_xfmr"}]
    A = np.zeros((len(nodes), len(branches)))
    for node in nodes:
        c = node
        while c in parent:
            c, k = parent[c]
            A[ix[node], k] = 1
        check(c in phases[root], "Unreachable source: " + node)
    M = np.zeros((len(nodes), len(sites)))
    for j, b in enumerate(sites):
        M[[ix[n] for n in phases[b]], j] = 1 / len(phases[b])
    A = sp.csr_matrix(A)
    M = sp.csr_matrix(M)
    # With downstream flow positive, deltaP=-F*Pder and likewise for Q.
    # Delta(V^2)=-2*A*(r*deltaP+x*deltaQ) on local per-unit bases.
    F = (A.T @ M).tocsr()
    br = pd.DataFrame(branches)
    H = (2 * A @ sp.diags(br.r) @ F).tocsr()
    J = (2 * A @ sp.diags(br.x) @ F).tocsr()
    depth = nx.single_source_shortest_path_length(g, root)
    dist = nx.single_source_dijkstra_path_length(g, root, weight="z")
    close = nx.closeness_centrality(g)
    features = np.array(
        [
            [
                close[b],
                g.degree(b),
                len(nx.single_source_shortest_path_length(g, b, cutoff=3)),
                depth[b],
                dist[b],
            ]
            for b in sites
        ]
    )
    X = StandardScaler().fit_transform(features)
    scores = []
    zones = {}
    for k in (2, 3, 4):
        labels = [
            KMeans(n_clusters=k, n_init=10, random_state=a.seed + j).fit_predict(X) for j in range(5)
        ]
        order = sorted(
            range(k), key=lambda i: (X[labels[0] == i] @ np.array([-1, -1, -1, 1, 1])).mean()
        )
        levels = {
            2: ["Central", "Peripheral"],
            3: ZONES,
            4: ["Central", "Intermediate 1", "Intermediate 2", "Peripheral"],
        }[k]
        zones[k] = np.array([levels[order.index(l)] for l in labels[0]])
        scores.append(
            [
                k,
                silhouette_score(X, labels[0]),
                np.mean([adjusted_rand_score(labels[0], t) for t in labels[1:]]),
            ]
        )
    csv(out, "zone_clustering_statistics", scores, ["k", "silhouette", "mean_adjusted_rand"])
    zone = zones[a.zones]
    frame = pd.DataFrame(
        features, columns=["closeness", "degree", "neighbors_3_hops", "depth", "impedance_index"]
    )
    frame["bus"] = sites
    frame["zone"] = zone
    for k, z in zones.items():
        frame["zone_k" + str(k)] = z
    frame["linear_dv_pu_per_kw"] = (M.T @ H).diagonal() / 2
    frame["electrical_vulnerability"] = (
        normalized_nonnegative(frame.impedance_index) +
        normalized_nonnegative(frame.linear_dv_pu_per_kw)
    ) / 2
    # A balanced site cannot use more than its tightest upstream phase rating.
    # This is a connection envelope, not a hosting-capacity study.
    fc = F.tocsc()
    bounds = []
    for j in range(len(sites)):
        col = fc.getcol(j)
        bounds.append(float(np.min(br.limit_kva.to_numpy()[col.indices] / col.data)) / INVERTER)
    frame["connection_limit_kw"] = bounds
    for b in sorted(buses, key=depth.get):
        if xy[b] == (0, 0) and b != root:
            xy[b] = xy[next(t for t in g[b] if depth[t] < depth[b])]
    for b in (root, "bus_xfmr"):
        if b in xy and xy[b] == (0, 0):
            xy[b] = xy.get("bus1", (0, 0))
    frame[["x", "y"]] = [xy[b] for b in sites]
    csv(out, "network_zones", frame)
    csv(out, "phase_branches", br)
    write_json(
        out / "network_audit.json",
        dict(
            name=C.Name(),
            source=root,
            buses=len(buses),
            loads=len(loads),
            nominal_kw=nominal,
            eligible=len(sites),
            connected=True,
            normal_open_stubs="excluded",
            phase_nodes=len(nodes),
        ),
    )
    print(
        f"{C.Name()}: {len(buses)} buses, {len(loads)} loads, {nominal:.3f} kW, {len(branches)} phase paths",
        flush=True,
    )
    return NS(
        master=master,
        root=root,
        g=g,
        xy=xy,
        phases=phases,
        kv=kv,
        nodes=nodes,
        vi=vi,
        sites=sites,
        nominal=nominal,
        loads=loads,
        br=br,
        meters=meters,
        M=M,
        F=F,
        H=H,
        J=J,
        frame=frame,
        zone=zone,
        site_limit=np.asarray(bounds),
        vulnerability=frame.electrical_vulnerability.to_numpy(),
        services={},
    )


def draw_network(net, out, cap=None):
    fig, ax = plt.subplots(figsize=(8, 10))
    for u, v in net.g.edges:
        ax.plot(*zip(net.xy[u], net.xy[v]), lw=0.7, c="#9b9b9b", zorder=0)
    f = net.frame
    if cap is None:
        for z, color in zip(sorted(set(net.zone)), ["#2166ac", "#e4ac3e", "#299960", "#8856a7"]):
            d = f[f.zone == z]
            ax.scatter(d.x, d.y, s=7, c=color, label=z, zorder=1)
    else:
        ax.scatter(f.x, f.y, s=5, c="lightgrey")
        cap = nameplate(cap)
        ok = cap > 1e-6
        if ok.any():
            k = cap[ok]
            dots = ax.scatter(
                f.x[ok],
                f.y[ok],
                s=7 + 25 * k / max(k.max(), 1e-9),
                c=k,
                cmap="YlOrRd",
                vmin=0,
                vmax=max(k.max(), 1e-9),
                edgecolors="black",
                linewidths=0.45,
            )
            fig.colorbar(dots, ax=ax, shrink=0.62, label="Installed nameplate (kW)")
        else:
            ax.set_title("No DER investment")
    ax.scatter(
        *net.xy[net.root],
        marker="*",
        s=210,
        c="red",
        edgecolors="black",
        label="Substation",
        zorder=5,
    )
    ax.legend(frameon=False)
    ax.axis("equal")
    ax.axis("off")
    save_plot(fig, out / ("LOAD_ZONE.png" if cap is None else "DER_BUS.png"))


def meter(net):
    # Phase-resolved sending-end P, Q and maximum conductor current. Transformer
    # loading also checks winding kVA at the receiving end.
    p, q, i, loading = np.empty((4, len(net.br)))
    for name, k, n, nc, line, amps in net.meters:
        C.SetActiveElement(name)
        pq = np.asarray(E.Powers()).reshape(-1, nc, 2)
        current = np.asarray(E.CurrentsMagAng()).reshape(-1, nc, 2)[:, :, 0]
        sl = slice(k, k + n)
        p[sl], q[sl] = pq[0, :n].T
        i[sl] = current[0, :n]
        if line:
            loading[sl] = current[:, :n].max(axis=0) / amps
        else:
            end = np.linalg.norm(pq[1:, :, :], axis=2)
            secondary = end[:, :n].max(axis=0) if len(end) == 1 else end.max()
            loading[sl] = np.maximum(np.hypot(p[sl], q[sl]), secondary) / net.ratings[sl]
    return p, q, i, loading


def snap(net):
    v = np.asarray(C.AllBusMagPu())[net.vi]
    p, q, i, u = meter(net)
    imp, react = -np.array(C.TotalPower())
    loss = C.Losses()[0] / 1000
    return NS(v=v, p=p, q=q, i=i, u=u, imp=imp, react=react, loss=loss)


def baseline_ac(net, df, season, cache):
    net.ratings = net.br.limit_kva.values
    key = digest([df.to_dict("list"), net.br.to_dict("list"), net.loads, net.signature])
    path = cache / (season + "_" + key[:12] + ".npz")
    if path.exists():
        with np.load(path) as z:
            return NS(**{k: z[k] for k in z.files})
    print("No-DER AC reference:", season, flush=True)
    allrows = []
    for r in df.itertuples():
        if r.hour == 0:
            compile_grid(net.master)
        S.LoadMult(float(r.load))
        S.Solve()
        check(S.Converged(), f"No-DER power flow failed: {season} {r.Index}")
        allrows.append(snap(net))
    data = {k: np.array([getattr(row, k) for row in allrows]) for k in vars(allrows[0])}
    check(all(np.isfinite(v).all() for v in data.values()), "Non-finite reference data")
    cache.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **data)
    tmp.replace(path)
    return NS(**data)


# ------------------------- Reusable stochastic model -------------------------
def service_rates(net, df, ref):
    """Per-kWh eligibility proxies, fixed before the investment optimization."""
    key = id(df)
    if key not in net.services:
        # Marginal loss proxy from the AC reference; only forward flow helps.
        loss = (net.F.T @ (2 * ref.p * net.br.r.to_numpy()).T).T
        loss = normalized_nonnegative(loss)
        # Maximum forward loading along each site's electrical path.
        fc = net.F.tocsc()
        load = np.zeros_like(loss)
        forward = np.where(ref.p > 0, ref.u, 0)
        for j in range(len(net.sites)):
            idx = fc.getcol(j).indices
            load[:,j] = forward[:,idx].max(axis=1)
        grid = (loss + np.clip(load,0,1)) / 2
        demand = df.load
        peak = (demand >= df.groupby("scenario").load.transform(lambda x: x.quantile(.85))).to_numpy(float)
        shape = grid.shape
        spatial = np.broadcast_to(net.vulnerability,shape)
        env = np.broadcast_to(np.clip(df.carbon.to_numpy()[:,None] / net.carbon_max,0,1),shape)
        net.services[key] = np.stack([grid,np.broadcast_to(peak[:,None],shape),spatial,env])
    return net.services[key]


def payouts(net, df, ref, w, dispatch, measured=None):
    pv, wind, ch, dis, _ = dispatch
    inj = pv + wind + dis - ch if measured is None else measured
    # Credit only renewable energy actually injected; never grid-charged storage.
    credit = np.minimum(pv + wind, np.maximum(inj,0))
    price = df.price.to_numpy()[:, None]
    bonus = ALPHA / 4 * np.maximum(price,0) * service_rates(net,df,ref)
    return np.concatenate([(price*inj)[None], bonus*np.asarray(w)[:,None,None]*credit[None]],axis=0)


class Solver:
    """Persistent CPLEX LP with lazy separation between solves. SciPy is opt-in."""

    def __init__(self, a, A, lo, hi, lb, ub):
        self.a = a
        self.A = A.tocsr()
        self.lo = lo
        self.hi = hi
        self.lb = lb
        self.ub = ub
        self.base = len(lb)
        self.engine = None
        self.binary = 0
        if a.solver == "cplex":
            import cplex

            m = self.engine = cplex.Cplex()
            m.set_log_stream(None)
            m.set_results_stream(None)
            m.parameters.threads.set(a.threads)
            m.parameters.advance.set(1)
            m.parameters.mip.tolerances.mipgap.set(1e-6)
            m.variables.add(lb=lb.tolist(), ub=ub.tolist())
            self.append(A, lo, hi)
            self.A = self.lo = self.hi = self.lb = self.ub = None

    def append(self, A, lo, hi):
        m = self.engine
        if m is None:
            self.A = sp.vstack([self.A, A], format="csr")
            self.lo = np.r_[self.lo, lo]
            self.hi = np.r_[self.hi, hi]
            return
        # Rows are either equalities or upper bounds.
        a = A.tocsr()
        a.sum_duplicates()
        a.eliminate_zeros()
        for start in range(0, a.shape[0], 5000):
            stop = min(a.shape[0], start + 5000)
            expr = []
            for i in range(start, stop):
                r = slice(a.indptr[i], a.indptr[i + 1])
                expr.append([a.indices[r].tolist(), a.data[r].tolist()])
            m.linear_constraints.add(
                lin_expr=expr,
                senses="".join(np.where(lo[start:stop] == hi[start:stop], "E", "L")),
                rhs=hi[start:stop].tolist(),
            )

    def add(self, A, rhs):
        self.append(A, np.full(len(rhs), -np.inf), np.asarray(rhs, dtype=float))

    def switches(self, n):
        start = self.base + self.binary
        self.binary += n
        if self.engine is not None:
            self.engine.variables.add(types="B" * n)
        else:
            self.A = sp.hstack([self.A, sp.csr_matrix((len(self.lo), n))], format="csr")
            self.lb = np.r_[self.lb, np.zeros(n)]
            self.ub = np.r_[self.ub, np.ones(n)]
        return start

    def solve(self, c, limit):
        m = self.engine
        if m is not None:
            m.parameters.timelimit.set(float(limit))
            m.objective.set_linear(list(enumerate(c.tolist())))
            try:
                m.solve()
            except Exception as e:
                if "1016" in str(e):
                    raise RuntimeError(
                        "CPLEX 1016: use the licensed Python 3.10 cplex installation. Check cplex.__file__."
                    ) from e
                raise
            sol = m.solution
            status = sol.get_status_string().lower()
            feasible = sol.is_primal_feasible()
            result = np.asarray(sol.get_values()) if feasible else None
            gap = sol.MIP.get_mip_relative_gap() if feasible and self.binary else None
            return (
                result,
                status,
                sol.get_objective_value() if feasible else None,
                m.linear_constraints.get_num(),
                gap,
            )
        r = milp(
            np.r_[c, np.zeros(self.binary)],
            integrality=np.r_[np.zeros(self.base), np.ones(self.binary)],
            constraints=LinearConstraint(self.A, self.lo, self.hi),
            bounds=Bounds(self.lb, self.ub),
            options={"time_limit": limit, "mip_rel_gap": 1e-6},
        )
        return r.x, r.message.lower(), r.fun, self.A.shape[0], getattr(r, "mip_gap", None)

    def close(self):
        if self.engine is not None:
            self.engine.end()


class Planner:
    def __init__(self, net, df, ref, a, fixed=None, indices=None):
        self.net, self.df, self.ref, self.a = net, df, ref, a
        self.idx = np.arange(len(net.sites)) if indices is None else np.array(indices)
        if fixed is not None:
            self.idx = np.flatnonzero(nameplate(fixed) > 1e-7)
        n = self.n = len(self.idx)
        T = len(df)
        L = self.L = n*T
        self.K = 4*n
        check(n > 0, "No investment sites")
        self.H = net.H[:,self.idx].tocsr()
        self.F = net.F[:,self.idx].tocsr()
        self.cost = capital()[-1]
        self.om = capital()[3]/365
        self.site = net.site_limit[self.idx] if fixed is None else nameplate(fixed)[self.idx]
        self.rate = service_rates(net,df,ref)[:,:,self.idx]
        I = sp.eye(L,format="csr")
        N = sp.eye(n,format="csr")
        Z = sp.csr_matrix((n,n))
        def repeat(vals):
            return sp.kron(np.asarray(vals).reshape(-1,1),N,format="csr")
        ones = repeat(np.ones(T))
        # Cyclic state within each representative day: free initial SOC, no free net energy.
        lag = np.arange(T)-1
        lag[::24] += 24
        diff = sp.kron(sp.eye(T)-sp.csr_matrix((np.ones(T),(np.arange(T),lag)),shape=(T,T)),N)
        # PV, wind, BESS power, BESS energy | PV, wind, charge, discharge, SOC, eligible.
        A = sp.bmat([
            [-repeat(df.solar),None,None,None,I,None,None,None,None,None],
            [None,-repeat(df.wind),None,None,None,I,None,None,None,None],
            [None,None,-ones,None,None,None,I,I,None,None],
            [None,None,None,-SOC_MAX*ones,None,None,None,None,I,None],
            [None,None,None,SOC_MIN*ones,None,None,None,None,-I,None],
            [None,None,None,None,-I,-I,None,None,None,I],
            [None,None,None,None,None,None,-ETA*I,I/ETA,diff,None],
        ],format="csr")
        hi = np.zeros(A.shape[0])
        lo = hi.copy()
        lo[:6*L] = -np.inf
        # Shared connection and duration envelope; storage power does not count in Pmax.
        limits = sp.bmat([[N,N,N,Z],[Z,Z,-a.bess_max_hours*N,N],
                          [Z,Z,a.bess_min_hours*N,-N]],format="csr")
        A = sp.vstack([A,sp.hstack([limits,sp.csr_matrix((3*n,6*L))])],format="csr")
        hi=np.r_[hi,self.site,np.zeros(2*n)]
        lo=np.r_[lo,np.full(3*n,-np.inf)]
        if a.pmax != "unlimited":
            A=sp.vstack([A,sp.csr_matrix(np.r_[np.ones(2*n),np.zeros(2*n+6*L)])],format="csr")
            hi=np.r_[hi,float(a.pmax)*net.nominal]
            lo=np.r_[lo,-np.inf]
        lb=np.zeros(self.K+6*L)
        ub=np.r_[np.tile(self.site,3),a.bess_max_hours*self.site,
                 np.tile(self.site,4*T),np.tile(a.bess_max_hours*self.site,T),np.tile(self.site,T)]
        if fixed is not None:
            lb[:self.K]=ub[:self.K]=fixed[:,self.idx].ravel()
        self.lp=Solver(a,A,lo,hi,lb,ub)
        self.cuts=set()
        self.exclusive=set()
        self.credit_switches=set()

    def objective(self,w):
        price=(self.df.price*self.df.prob).to_numpy()[:,None]
        p=np.broadcast_to(price,(len(self.df),self.n))
        bonus=ALPHA/4*np.maximum(p,0)*np.einsum("i,itj->tj",w,self.rate)
        return npv_scale() * np.r_[np.repeat(self.cost+self.om,self.n),-p.ravel(),-p.ravel(),
                     p.ravel(),-p.ravel(),np.zeros(self.L),-bonus.ravel()]


    def linear(self, op):
        delta = op[0] + op[1] + op[3] - op[2]
        # Unity power factor operating point for new inverters. Reactive load,
        # shunts and baseline tap ratios enter via the AC reference, Q=Q0.
        v2 = self.ref.v**2 + (self.H @ delta.T).T
        p = self.ref.p - (self.F @ delta.T).T
        return NS(v2=v2, p=p, q=self.ref.q, u=np.hypot(p, self.ref.q) / self.net.ratings)

    def separate(self, op, lin, credit):
        # For fixed Q the circle is exactly an interval in P. Only add violated
        # rows, checking every branch and phase again after each solve.
        bad = np.flatnonzero((np.minimum(op[2], op[3]) > 1e-6).ravel())
        bad = [int(i) for i in bad if i not in self.exclusive]
        if bad:
            self.exclusive.update(bad)
            k = len(bad)
            start = self.lp.switches(k)
            big = self.site[np.array(bad) % self.n]
            rows = np.repeat(np.arange(2 * k), 2)
            cols = np.column_stack(
                (
                    self.K + 2 * self.L + np.array(bad),
                    start + np.arange(k),
                    self.K + 3 * self.L + np.array(bad),
                    start + np.arange(k),
                )
            ).ravel()
            self.lp.add(
                sp.csr_matrix(
                    (np.column_stack([np.ones(k),-big,np.ones(k),big]).ravel(), (rows, cols)), shape=(2 * k, start + k)
                ),
                np.column_stack([np.zeros(k),big]).ravel(),
            )
        # Add the export/import disjunction only if the LP claims excessive credit.
        # Credit <= max(net injection,0); when importing, credit must be zero.
        inj = op[0]+op[1]-op[2]+op[3]
        excessive = np.flatnonzero((credit > np.maximum(inj,0)+1e-6).ravel())
        fresh = [int(i) for i in excessive if i not in self.credit_switches]
        if fresh:
            self.credit_switches.update(fresh)
            start = self.lp.switches(len(fresh))
            rr, cc, vv, rhs = [], [], [], []
            for j,i in enumerate(fresh):
                m = self.site[i % self.n]
                # z=0: credit <= net injection; z=1: credit=0.
                rr.extend([2*j]*6+[2*j+1]*2)
                cc.extend([self.K+k*self.L+i for k in (0,1,2,3,5)]+[start+j,
                           self.K+5*self.L+i,start+j])
                vv.extend([-1,-1,1,-1,1,-m,1,m])
                rhs.extend([0,m])
            self.lp.add(sp.csr_matrix((vv,(rr,cc)),shape=(2*len(fresh),start+len(fresh))),rhs)
        violations = [
            ("v+", lin.v2 > VHI**2 + 1e-7),
            ("v-", lin.v2 < VLO**2 - 1e-7),
            ("thermal", lin.u > 1 + 1e-7),
        ]
        cuts = []
        for kind, mask in violations:
            for t, i in np.argwhere(mask):
                key = (kind, t, i)
                if key in self.cuts:
                    continue
                self.cuts.add(key)
                if kind == "thermal":
                    sq = self.net.ratings[i] ** 2 - self.ref.q[t, i] ** 2
                    if sq < 0:
                        raise ArithmeticError("Reference reactive flow alone exceeds rating")
                    for sign in (-1, 1):
                        cuts.append((t, self.F[i], sign, math.sqrt(sq) + sign * self.ref.p[t, i]))
                else:
                    sign = 1 if kind == "v+" else -1
                    cuts.append(
                        (
                            t,
                            self.H[i],
                            sign,
                            sign * ((VHI if sign == 1 else VLO) ** 2 - self.ref.v[t, i] ** 2),
                        )
                    )
        if cuts:
            self.add_rows(cuts)
        return len(bad) + len(cuts) + len(fresh)

    def add_rows(self, cuts):
        data = []
        cols = []
        ptr = [0]
        rhs = []
        for t, row, sg, bound in cuts:
            for j, sign in enumerate((1, 1, -1, 1)):
                cols.extend(self.K + j * self.L + t * self.n + row.indices)
                data.extend(sg * sign * row.data)
            ptr.append(len(data))
            rhs.append(bound)
        self.lp.add(
            sp.csr_matrix((data, cols, ptr), shape=(len(cuts), self.lp.base + self.lp.binary)), rhs
        )

    def correct(self, lin, ac):
        # These local residual margins belong to this case only.
        cuts = []
        for t, i in np.argwhere((ac.v < VLO - AC_TOL) | (ac.v > VHI + AC_TOL)):
            sign = 1 if ac.v[t, i] > VHI else -1
            target = VHI - 0.001 if sign == 1 else VLO + 0.001
            cuts.append(
                (
                    t,
                    self.H[i],
                    sign,
                    sign * (target**2 - ac.v[t, i] ** 2 + lin.v2[t, i] - self.ref.v[t, i] ** 2),
                )
            )
        for t, i in np.argwhere(ac.u > 1 + AC_TOL):
            margin = max(0.0, lin.u[t, i] - (ac.u[t, i] - 1) - 0.005)
            limit = math.sqrt(max(0, (self.net.ratings[i] * margin) ** 2 - lin.q[t, i] ** 2))
            for sign in (-1, 1):
                cuts.append((t, self.F[i], sign, limit + sign * self.ref.p[t, i]))
        if cuts:
            self.add_rows(cuts)
        return len(cuts)

    def solve(self, w, stats):
        start = time.perf_counter()
        c = self.objective(w)
        for k in range(CUT_LIMIT):
            left = self.a.time_limit - (time.perf_counter() - start)
            if left <= 0:
                return None, "Time Limit"
            x, status, obj, m, gap = self.lp.solve(c, left)
            stats.append(
                dict(
                    status=status,
                    seconds=time.perf_counter() - start,
                    variables=self.lp.base + self.lp.binary,
                    binary=self.lp.binary,
                    constraints=m,
                    objective=None if obj is None else -obj,
                    relative_gap=gap,
                    rss_mb=psutil.Process().memory_info().rss / 1e6,
                )
            )
            if x is None:
                return None, (
                    "Time Limit"
                    if "time" in status
                    else "Optimization Infeasible" if "infeasible" in status else "Numerical Error"
                )
            if "numerical" in status or "unbounded" in status or not np.isfinite(x).all():
                return None, "Numerical Error"
            part = x[: self.lp.base]
            dispatch = part[self.K:].reshape(6,-1,self.n)
            op, credit = dispatch[:5], dispatch[5]
            lin = self.linear(op)
            if self.separate(op, lin, credit):
                continue
            if (
                lin.u.max() > 1 + AC_TOL
                or lin.v2.max() > VHI**2 + AC_TOL
                or lin.v2.min() < VLO**2 - AC_TOL
                or np.minimum(op[2], op[3]).max() > 1e-5
                or np.max(credit-np.maximum(op[0]+op[1]-op[2]+op[3],0)) > 1e-5
            ):
                return None, "Numerical Error"
            full = np.zeros((5, len(self.df), len(self.net.sites)))
            cap = np.zeros((4,full.shape[2]))
            full[:, :, self.idx] = op
            cap[:,self.idx] = part[:self.K].reshape(4,self.n)
            check(np.isclose(c @ part, obj, atol=1e-5), "Solver objective mismatch")
            # The maximum eligible quantity is feasible after separation. Reconcile a
            # time-limited incumbent in case its positive credit was not maximized.
            actual_credit=np.minimum(op[0]+op[1],np.maximum(op[0]+op[1]-op[2]+op[3],0))
            corrected=-float(c[:self.K+5*self.L]@part[:self.K+5*self.L]+
                             c[self.K+5*self.L:]@actual_credit.ravel())
            if "optimal" in status:
                check(np.isclose(corrected,-obj,atol=1e-4),"Credit/objective mismatch")
            stats[-1]["reconciled_objective"]=corrected
            return NS(op=full, cap=cap, lin=lin, obj=corrected), (
                "Optimal" if "optimal" in status else "Feasible"
            )
        return None, "Numerical Error"


# ----------------------- Nonlinear AC verification ------------------------
def simulate(net, df, ref, sol):
    active = np.flatnonzero(nameplate(sol.cap) > 1e-7)
    n = len(df)
    ids = net.M[:, active].T.tocsr()
    pset = (sol.op[0] + sol.op[1] - sol.op[2] + sol.op[3])[:, active]
    rating = nameplate(sol.cap)[active] * INVERTER
    failures = []
    pm = np.zeros_like(pset)
    qm = pm.copy()
    if not len(active):
        return NS(**vars(ref), pm=pm, qm=qm, active=active, failures=failures)
    data = []
    for t, row in enumerate(df.itertuples()):
        if row.hour == 0:
            compile_grid(net.master)
            devices = []
            for j, i in enumerate(active):
                b = net.sites[i]
                ph = net.phases[b]
                # Fixed negative constant-PQ elements avoid multiplying DER power by
                # LoadMult. Each energized leg receives its share, including split phase.
                for k, node in enumerate(ph):
                    name = f"li4_{i}_{k}"
                    dss.Text.Command(
                        f"new load.{name} phases=1 bus1={node}.0 conn=wye kv={net.kv[b]:.12g} model=1 status=fixed kW=0 kvar=0 vminpu=.7 vmaxpu=1.3"
                    )
                    devices.append((name, j, len(ph)))
        S.LoadMult(float(row.load))
        q = np.zeros(len(active))
        for name, j, count in devices:
            dss.Loads.Name(name)
            dss.Loads.kW(-float(pset[t, j]) / count)
        for iteration in range(VV_ITER):
            for name, j, count in devices:
                dss.Loads.Name(name)
                dss.Loads.kvar(-float(q[j]) / count)
            S.Solve()
            if not S.Converged():
                failures.append([t, "AC convergence", "circuit", iteration, VV_ITER])
                break
            v = ids @ np.array(C.AllBusMagPu())[net.vi]
            limit = np.sqrt(np.maximum(0, rating**2 - pset[t] ** 2))
            target = np.clip(np.interp(v, VV_X, VV_Y) * rating, -limit, limit)
            if np.all(np.abs(target - q) <= VV_TOL):
                break
            q = 0.5 * (q + target)
        else:
            failures.append([t, "Volt-VAR convergence", "inverters", VV_ITER, VV_ITER])
        data.append(snap(net))
        for name, j, count in devices:
            dss.Loads.Name(name)
            pval, qval = E.Powers()[:2]
            pm[t, j] -= pval
            qm[t, j] -= qval
        for j in range(len(active)):
            if (
                abs(pm[t, j] - pset[t, j]) > 0.001
                or abs(qm[t, j] - q[j]) > 0.001
                or math.hypot(pm[t, j], qm[t, j]) > rating[j] + 0.001
            ):
                failures.append(
                    [t, "PQ tracking or kVA", net.sites[active[j]], pm[t, j], pset[t, j]]
                )
    return NS(
        **{k: np.array([getattr(r, k) for r in data]) for k in vars(data[0])},
        pm=pm,
        qm=qm,
        active=active,
        failures=failures,
    )


def violations(net, ac):
    bad = list(ac.failures)
    for k in ("v", "p", "q", "i", "u", "imp", "loss", "pm", "qm"):
        if not np.isfinite(getattr(ac, k)).all():
            bad.append([0, "Non-finite", k, None, None])
    for t, i in np.argwhere((ac.v < VLO - AC_TOL) | (ac.v > VHI + AC_TOL)):
        bad.append([t, "voltage", net.nodes[i], ac.v[t, i], VLO if ac.v[t, i] < VLO else VHI])
    for t, i in np.argwhere(ac.u > 1 + AC_TOL):
        bad.append([t, "loading", net.br.element[i] + "." + str(net.br.phase[i]), ac.u[t, i], 1.0])
    return bad


def diagnostic(net, df, ref, sol, ac, out, w, bad, detail):
    p = df.prob.values
    raw = payouts(net, df, ref, w, sol.op)
    gross = raw.sum(axis=2) @ p
    cost = capital()
    x = sol.cap.sum(axis=1)
    audit = dict(zip(NAMES, gross))
    audit.update(
        investment_daily=float(cost[-1] @ x),
        operating_daily=float(cost[3] @ x / 365),
        penalties=0.0,
        shed_kwh=0.0,
        overload_relaxation=0.0,
        objective=sol.obj,
    )
    audit["objective_units"] = "USD per representative day, equivalent pre-tax margin"
    audit["residual"] = gross.sum() - audit["investment_daily"] - audit["operating_daily"] - sol.obj
    csv(out, "objective_breakdown", [audit])
    check(abs(audit["residual"]) < 1e-4 + 1e-8*abs(sol.obj), "Unreconciled objective")
    v = np.sqrt(np.maximum(0, sol.lin.v2))
    err = []
    for metric, y, z in [
        ("V_pu", v, ac.v),
        ("P_kW", sol.lin.p, ac.p),
        ("Q_kvar", sol.lin.q, ac.q),
        ("loading_pu", sol.lin.u, ac.u),
    ]:
        delta = y - z
        err.append([metric, np.mean(abs(delta)), np.sqrt(np.mean(delta**2)), np.max(abs(delta))])
    csv(out, "linear_vs_AC_errors", err, ["metric", "MAE", "RMSE", "maximum_absolute"])
    cols = ["scenario", "hour", "prob"]
    h = df[cols].copy()
    h["V_min"] = ac.v.min(axis=1)
    h["V_mean"] = ac.v.mean(axis=1)
    h["V_max"] = ac.v.max(axis=1)
    h["max_current_a"] = ac.i.max(axis=1)
    h["max_loading"] = ac.u.max(axis=1)
    h["substation_kw"] = ac.imp
    h["substation_kvar"] = ac.react
    h["loss_kw"] = ac.loss
    h["reference_loss_kw"] = ref.loss
    h["loss_reduction_kw"] = ref.loss-ac.loss
    h["reference_max_loading"] = ref.u.max(axis=1)
    h["loading_reduction"] = h.reference_max_loading-h.max_loading
    h["converged"] = ~h.index.isin([r[0] for r in ac.failures if "convergence" in r[1]])
    h["valid"] = ~h.index.isin([r[0] for r in bad])
    csv(out, "AC_validation", h)
    csv(
        out,
        "AC_violations",
        [[int(df.scenario.iloc[t]), int(df.hour.iloc[t]), *b] for t, *b in bad],
        ["scenario", "hour", "type", "element", "observed", "limit_or_target"],
    )
    slack = h[cols].copy()
    slack["voltage_lower_pu"] = h.V_min - VLO
    slack["voltage_upper_pu"] = VHI - h.V_max
    slack["thermal_pu"] = 1 - h.max_loading
    slack["linear_thermal_pu"] = 1 - sol.lin.u.max(axis=1)
    slack["linear_lower_pu"] = v.min(axis=1) - VLO
    slack["linear_upper_pu"] = VHI - v.max(axis=1)
    csv(out, "constraint_slacks", slack)
    if detail:
        np.savez_compressed(
            out / "phase_results.npz",
            nodes=np.array(net.nodes),
            voltage_pu=ac.v,
            branch_kw=ac.p,
            branch_kvar=ac.q,
            current_a=ac.i,
            loading=ac.u,
            linear_voltage_pu=v,
            linear_kw=sol.lin.p,
            linear_kvar=sol.lin.q,
        )
    return h


def operation(net, df, ref, sol, ac, out, w, h):
    # Gross PV/wind are scheduled setpoints conditional on verified net active
    # tracking. Reconcile meter residuals to market/grid/spatial payments.
    op = sol.op.copy()
    inj = np.zeros_like(op[0])
    inj[:, ac.active] = ac.pm
    pay = payouts(net,df,ref,w,op,inj)

    h = h.copy()
    h["Price"] = df.price
    h["renewable_eligible_kw"] = np.minimum(op[0]+op[1],np.maximum(inj,0)).sum(axis=1)
    h["storage_charge_cost"] = df.price*op[2].sum(axis=1)
    h["Load"] = ac.imp + inj.sum(axis=1) - ac.loss
    for label, values in zip(FLOW, op):
        h[label] = values.sum(axis=1)
    h["SoC_Pct"] = 100 * h.SOC / sol.cap[3].sum() if sol.cap[3].sum() > 1e-7 else np.nan
    h[NAMES] = pay.sum(axis=2).T
    h["Revenue"] = h[NAMES].sum(axis=1)
    h["market_schedule_error_usd"] = h.Market - df.price*(op[0]+op[1]-op[2]+op[3]).sum(axis=1)
    h["Subsidy"] = h[NAMES[1:]].sum(axis=1)
    check(h.Subsidy.min()>=-1e-8,"Negative public subsidy")
    check((h.Subsidy-ALPHA*np.maximum(h.Price,0)*h.renewable_eligible_kw).max()<1e-6,
          "Public subsidy exceeds policy cap")
    h["base_kg"] = np.maximum(0, ref.imp) * df.carbon
    h["project_kg"] = np.maximum(0, ac.imp) * df.carbon
    h["avoided_kg"] = h.base_kg - h.project_kg
    h["constant_avoided_kg"] = (np.maximum(0, ref.imp) - np.maximum(0, ac.imp)) * OLD_CO2
    h["renewable"] = h.PV + h.Wind
    h["local"] = np.minimum(np.maximum(inj.sum(axis=1), 0), h.Load)
    peak = df.load >= df.groupby("scenario").load.transform(lambda x: x.quantile(0.85))
    h["peak_gen"] = h.local * peak
    h["peak_load"] = h.Load * peak
    h["voltage_deviation"] = np.abs(ac.v - 1).mean(axis=1)
    h["Grid_Power"] = np.maximum(0, ac.imp)
    csv(out, "hourly_results", h)
    for name, metric in [
        ("baseline_emissions", "base_kg"),
        ("DER_emissions", "project_kg"),
        ("avoided_emissions", "avoided_kg"),
    ]:
        csv(
            out,
            name,
            h[
                ["scenario", "hour", "prob", metric]
                + (["constant_avoided_kg"] if name == "avoided_emissions" else [])
            ],
        )
    detail = pd.DataFrame(
        dict(
            scenario=np.repeat(df.scenario.values, len(ac.active)),
            hour=np.repeat(df.hour.values, len(ac.active)),
            bus=np.tile(np.array(net.sites)[ac.active], len(df)),
            measured_kw=ac.pm.ravel(),
            measured_kvar=ac.qm.ravel(),
        )
    )
    for label, values in zip(FLOW + NAMES, [*op, *pay]):
        detail[label] = values[:, ac.active].ravel()
    csv(out, "validated_dispatch", detail)
    daily = h.groupby("scenario").agg(
        prob=("prob", "first"),
        revenue=("Revenue", "sum"),
        intraday_sd=("Revenue", lambda v: v.std(ddof=0)),
        subsidy=("Subsidy", "sum"),
    )
    csv(out, "scenario_daily_revenues", daily.reset_index())
    mean = daily.prob @ daily.revenue
    sd = np.sqrt(daily.prob @ ((daily.revenue - mean) ** 2))
    node = pd.DataFrame((pay.transpose(0, 2, 1) @ df.prob.values).T, columns=NAMES)
    node["bus"] = net.sites
    node["zone"] = net.zone
    node["kW"] = nameplate(sol.cap)
    node["electrical_vulnerability"] = net.vulnerability
    node["revenue"] = node[NAMES].sum(axis=1)
    node["subsidy"] = node[NAMES[1:]].sum(axis=1)
    csv(out, "bus_payments", node)
    hh = h.select_dtypes("number").drop(columns=["hour", "scenario", "prob"])
    totals = hh.fillna(0).T @ df.prob.values
    return NS(node=node, mean=mean, sd=sd, daily=daily, totals=totals, h=h)


def primal_audit(a, net, df, sol):
    """Independent capacity, SOC, availability and penetration verification."""
    pv, wind, ch, dis, soc = sol.op
    x = sol.cap
    lag = np.roll(soc,1,axis=0)
    lag[::24] = soc[23::24]
    residual = float(np.max(abs(soc-lag-ETA*ch+dis/ETA)))
    audit = dict(
        soc_residual_kwh=residual,
        overlap_kw=float(np.max(np.minimum(ch,dis))),
        charge_discharge_excess=float(np.max(ch+dis-x[2])),
        energy_excess=float(max(np.max(soc-SOC_MAX*x[3]),np.max(SOC_MIN*x[3]-soc))),
        availability_excess=float(max(np.max(pv-df.solar.values[:,None]*x[0]),
                                     np.max(wind-df.wind.values[:,None]*x[1]))),
        duration_excess=float(max(np.max(x[3]-a.bess_max_hours*x[2]),
                                  np.max(a.bess_min_hours*x[2]-x[3]))),
        nodal_excess=float(np.max(nameplate(x)-net.site_limit)),
        negative_power=float(-min(x.min(),sol.op.min())),
        global_excess=0.0 if a.pmax=="unlimited" else x[:2].sum()-float(a.pmax)*net.nominal,
    )

    return audit


def slice_ac(ac, sl):
    """Preserve active site indices and translate global AC failure indices."""
    return NS(**{k: v[sl] for k,v in vars(ac).items() if k not in ("active","failures")},
              active=ac.active,
              failures=[[t-sl.start,*rest] for t,*rest in ac.failures if sl.start <= t < sl.stop])


def annual_model(net, sets, refs, out):
    """Four conditional scenario sets -> one joint annual deterministic equivalent."""
    frames, slices, rates = [], {}, []
    offset = scenario_offset = 0
    for season, days in DAYS.items():
        d = sets[season]
        check(len(d)%24 == 0 and np.array_equal(d.hour.to_numpy(),np.tile(np.arange(24),len(d)//24)),
              "Each scenario must contain 24 consecutive hours")
        check(np.isclose(d.prob.sum()/24,1), "Conditional probabilities must sum to one")
        check(np.allclose(d.prob.to_numpy().reshape(-1,24),d.prob.to_numpy()[::24,None]),
              "Probability must be constant within a day")
        f = d.copy()
        f["local_scenario"] = f.scenario
        f["scenario"] = np.repeat(np.arange(scenario_offset,scenario_offset+len(d)//24),24)
        f["season"] = season
        f["conditional_probability"] = f.prob
        f["prob"] *= days/365
        slices[season] = slice(offset,offset+len(f))
        frames.append(f)
        rates.append(service_rates(net,d,refs[season]))
        offset += len(f)
        scenario_offset += len(f)//24
    df = pd.concat(frames,ignore_index=True)
    check(np.isclose(df.prob.sum(),24), "Annual probability mass mismatch")
    ref = NS(**{k:np.concatenate([getattr(refs[season],k) for season in DAYS],axis=0)
                for k in vars(refs[next(iter(DAYS))])})
    net.services[id(df)] = np.concatenate(rates,axis=1)
    summary = df.iloc[::24][["season","scenario","local_scenario","conditional_probability","prob"]].copy()
    summary["represented_days"] = summary.prob*365
    check(np.isclose(summary.represented_days.sum(),365),"Invalid annual day count")
    csv(out,"annual_scenario_probabilities",summary)
    csv(out,"annual_stochastic_scenarios",df)
    n = len(net.sites)
    write_json(out/"annual_model_size.json",dict(sites=n,hours=len(df),scenarios=len(df)//24,
        first_stage_variables=4*n,second_stage_continuous_variables=6*n*len(df),
        initial_constraints=7*n*len(df)+3*n+(0 if getattr(net,"unlimited",False) else 1),
        note="Before separated electrical constraints and any binary disjunctions."))
    print(f"Annual model: {len(df)//24} representative days, {len(df)} hours, "
          f"{4*n+6*n*len(df):,} base variables",flush=True)
    return df,ref,slices


def scheduled_daily_margin(net,df,ref,sol,w):
    x = sol.cap.sum(axis=1)
    return float(payouts(net,df,ref,w,sol.op).sum(axis=(0,2)) @ df.prob
                 - (capital()[-1]+capital()[3]/365) @ x)


# --------------------- Financial and distribution metrics -------------------
def gini(values):
    v = np.sort(np.array(values, dtype=float))
    if v.min() < -1e-6 or v.sum() < 1e-8:
        return np.nan
    v = np.maximum(v, 0)
    n = len(v)
    return float(np.dot(2 * np.arange(1, n + 1) - n - 1, v) / (n * v.sum()))


def irr(cf):
    # Never silently choose between multiple admissible real roots.
    if not (min(cf) < 0 < max(cf)):
        return np.nan
    roots = np.roots(cf[::-1])
    real = [float(1 / r.real - 1) for r in roots if abs(r.imag) < 1e-7 and r.real > 0]
    return real[0] if len(real) == 1 else np.nan


def finances(x, market, sub, gen, out):
    inv, dep, res, om, disc, _ = capital()
    inv,dep,res,om = x @ inv,x @ dep,x @ res,float(x @ om)
    years = np.arange(len(inv))
    operation = (years > 0).astype(float)
    cash = pd.DataFrame(
        dict(
            year=years,
            investment=inv,
            book_depreciation=dep,
            residual=res,
            opex=om * operation,
            market=market * operation,
            subsidy=sub * operation,
        )
    )
    before = cash.market - cash.opex
    cash["tax_without"] = (before - cash.book_depreciation) * TAX
    cash["tax_with"] = cash.tax_without + cash.subsidy * TAX
    cash["without"] = before - cash.investment + cash.residual - cash.tax_without
    cash["with_incentives"] = cash.without + cash.subsidy * (1 - TAX)
    cash["discount_factor"] = disc
    cash["discounted_with"] = disc * cash.with_incentives
    cash["discounted_without"] = disc * cash.without
    csv(out, "annual_cash_flow", cash)
    nw = cash.without @ disc
    na = cash.with_incentives @ disc
    gross = cash.subsidy @ disc
    received = gross * (1 - TAX)
    required = max(0.0, -nw)
    excess = max(0.0, received - required)
    check(np.isclose(na - nw, received, atol=1e-5), "Inconsistent tax treatment")
    k = dict(
        Total_Capex=inv[0],
        Annual_OPEX=om,
        Annual_Market=market,
        Annual_Subsidy=sub,
        Annual_Revenue=sub + market,
        Annual_Net_Operating_Cash=cash.with_incentives.iloc[1],
        NPV_without_incentives=nw,
        NPV_with_incentives=na,
        IRR_without=irr(cash.without.to_numpy()),
        IRR_with=irr(cash.with_incentives.to_numpy()),
        received_subsidy=received,
        public_present_value=gross,
        required_subsidy=required,
        excess_subsidy=excess,
        Windfall_Profit_Index=ratio(excess, received),
        ROI_25y_Pct=100 * ratio(cash.with_incentives.sum(), inv[0]),
        LCOE_USD_kWh=ratio(
            (cash.investment + cash.opex - cash.residual) @ disc, gen * disc[1:].sum()
        ),
        Private_Investment_Leverage=ratio(inv[0], gross),
    )
    csv(out, "financial_indicators", [k])
    for label in [
        "NPV_without_incentives",
        "NPV_with_incentives",
        "required_subsidy",
        "excess_subsidy",
        "Windfall_Profit_Index",
    ]:
        csv(out, "windfall_index" if label.startswith("Windfall") else label, [{label: k[label]}])
    sensitivity = []
    for r, alpha in [
        (WACC, ALPHA),
        (max(0.001, WACC - 0.01), ALPHA),
        (WACC + 0.01, ALPHA),
        (WACC, ALPHA - 0.05),
        (WACC, ALPHA + 0.05),
    ]:
        change = (alpha - ALPHA) * sub / ALPHA * operation * (1 - TAX)
        sensitivity.append(
            [r, alpha, (cash.with_incentives + change) @ (1 + r) ** (-years.astype(float))]
        )
    csv(out, "fixed_dispatch_sensitivity", sensitivity, ["real_wacc", "alpha", "NPV_USD"])
    return k


def indicators(a, net, results, w, out):
    first = results[next(iter(DAYS))]
    cap = first.cap
    for season in DAYS:
        check(np.array_equal(results[season].cap,cap),"First-stage capacity must be shared")
    daily = pd.concat([results[season].daily.reset_index().assign(
        prob=results[season].daily.prob*days/365,season=season)
        for season,days in DAYS.items()],ignore_index=True)
    mean = float(daily.prob @ daily.revenue)
    r = NS(cap=cap,node=first.node,daily=daily,mean=mean,
           sd=float(np.sqrt(daily.prob @ (daily.revenue-mean)**2)),
           h=pd.concat([results[season].h.assign(prob=results[season].h.prob*days/365,season=season)
                        for season,days in DAYS.items()],ignore_index=True),
           totals=sum(results[season].totals*days/365 for season,days in DAYS.items()))
    daily = daily.rename(columns={"scenario":"local_scenario"})
    daily.insert(0,"scenario",np.arange(len(daily)))
    csv(out,"annual_scenario_daily_revenues",daily)
    cap = r.cap
    x = cap.sum(axis=1)
    installed = nameplate(cap).sum()
    annual = sum(results[s].totals * days for s, days in DAYS.items())
    k = finances(x, annual.Market, annual.Subsidy, annual.renewable, out)
    k.update(zip(WEIGHT_COLUMNS, w))
    k["capacity_fingerprint"] = digest((np.round(cap,4)+0.0).tolist())
    k["Annual_Total_Discharge_kWh"] = annual.Discharge
    k["Annual_Renewable_kWh"] = annual.renewable
    k["Renewable_Captured_Price_USD_MWh"] = ratio(
        sum((results[s].h.prob * results[s].h.Price * results[s].h.renewable).sum()*days
            for s,days in DAYS.items())*1000,annual.renewable)
    inv,dep,res,om,disc,_ = capital()
    pv_cost = (inv-res) @ disc + om*disc[1:].sum()
    k["Renewable_LCOE_USD_kWh"] = ratio(float(x[:2]@pv_cost[:2]),annual.renewable*disc[1:].sum())
    k["BESS_LCOS_fixed_USD_kWh"] = ratio(float(x[2:]@pv_cost[2:]),annual.Discharge*disc[1:].sum())
    k["BESS_LCOS_including_charge_USD_kWh"] = ratio(
        float(x[2:]@pv_cost[2:])+annual.storage_charge_cost*disc[1:].sum(),
        annual.Discharge*disc[1:].sum())
    k["Portfolio_Cost_per_Renewable_kWh"] = k["LCOE_USD_kWh"]
    k["LCOE_USD_kWh"] = k["Renewable_LCOE_USD_kWh"]
    k["Annual_Loss_Reduction_kWh"] = annual.loss_reduction_kw
    k["Annual_Credited_Renewable_kWh"] = annual.renewable_eligible_kw

    k.update(season="annual", pmax=a.pmax, Sim_ID=case_id(w))
    node = r.node.copy()
    for col in NAMES + ["revenue", "subsidy"]:
        node[col] = sum(results[s].node[col] * days for s, days in DAYS.items())
    check(np.isclose(node.subsidy.sum(), annual.Subsidy), "Subsidy reconciliation failed")
    csv(out, "annual_bus_payments", node)
    zones = node.groupby("zone")[["kW", "revenue", "subsidy"]].sum()
    csv(out, "zone_payments", zones.reset_index())
    z = zones.loc["Peripheral"]
    c = zones.loc["Central"]
    carbon = annual.avoided_kg / 1000
    raw_disparity=ratio(ratio(z.revenue,z.kW),ratio(c.revenue,c.kW))
    parity=min(raw_disparity,1/raw_disparity) if np.isfinite(raw_disparity) and raw_disparity>0 else np.nan
    k.update(
        Raw_Revenue_Disparity_Ratio=raw_disparity,
        has_investment=bool(installed > 1e-7),
        Total_Revenue_Daily=r.mean,
        Revenue_Volatility=r.sd,
        Intraday_SD=r.daily.prob @ r.daily.intraday_sd,
        Grid_Congestion_Max_Pct=100 * r.h.max_loading.max(),
        Tech_Losses_Total_kWh=r.totals.loss_kw,
        Voltage_Deviation_Avg=r.totals.voltage_deviation / 24,
        Self_Sufficiency_Pct=100 * ratio(r.totals.local, r.totals.Load),
        Peak_Coincidence_Pct=100 * ratio(r.totals.peak_gen, r.totals.peak_load),
        Spatial_Equity_Pct=100 * ratio(float(net.vulnerability @ nameplate(cap)), installed),
        Peripheral_Share_Pct=100 * ratio(z.kW,installed),
        CO2_Avoided_Tons_Year=carbon,
        constant_CO2_t_year=annual.constant_avoided_kg / 1000,
        Annual_Environmental=annual.Environmental,
        Incentivized_Carbon_Cost=ratio(annual.Environmental, carbon),
        Subsidy_Intensity=ratio(annual.Subsidy, annual.renewable / 1000),
        Incentive_Gini=gini(node.subsidy),
        Capacity_Gini=gini(node.kW),
        Revenue_Disparity_Ratio=parity,
        Installed_kW=installed,
        Renewable_Installed_kW=float(x[:2].sum()),
        BESS_Installed_kW=float(x[2]),
        BESS_Installed_kWh=float(x[3]),
        Daily_Subsidy=r.totals.Subsidy,
        Annual_Net_Profit_Year1=k["Annual_Net_Operating_Cash"] - capital()[1][:,1] @ x,
    )
    for col in NAMES:
        k["Annual_" + col] = annual[col]
    for zone in zones.index:
        k[zone + "_kW"] = zones.loc[zone, "kW"]
    csv(
        out,
        "carbon_abatement_cost",
        [
            dict(
                annual_environmental_usd=annual.Environmental,
                avoided_t=carbon,
                usd_per_t=k["Incentivized_Carbon_Cost"],
                direct_weight_in_numerator=True,
            )
        ],
    )
    limit = np.nan if a.pmax == "unlimited" else net.nominal * float(a.pmax)
    k["Pmax_slack_kw"] = limit - x[:2].sum()
    k["Pmax_binding"] = bool(abs(k["Pmax_slack_kw"]) < 1e-5) if np.isfinite(limit) else None
    csv(
        out,
        "penetration_statistics",
        [
            dict(
                nominal_load_kw=net.nominal,
                installed_kw=installed,
                renewable_kw=x[:2].sum(),
                storage_kw=x[2],
                storage_kwh=x[3],
                limit_kw=limit,
                slack_kw=k["Pmax_slack_kw"],
                binding=k["Pmax_binding"],
            )
        ],
    )
    csv(
        out,
        "binding_constraints",
        [
            dict(
                pmax=k["Pmax_binding"],
                site_count=int(np.sum(nameplate(cap) > net.site_limit - 1e-5)),
                voltage=bool(r.h.V_min.min() < VLO + 1e-5 or r.h.V_max.max() > VHI - 1e-5),
                thermal=bool(r.h.max_loading.max() > 1 - 1e-5),
            )
        ],
    )
    csv(
        out,
        "installed_capacity_by_technology",
        pd.DataFrame(
            dict(
                bus=net.sites,
                zone=net.zone,
                PV_kw=cap[0],
                Wind_kw=cap[1],
                BESS_kw=cap[2],
                BESS_kwh=cap[3],
            )
        ),
    )
    financial = pd.read_csv(out/"financial_indicators.csv")
    for label in ["LCOE_USD_kWh","Renewable_LCOE_USD_kWh","Portfolio_Cost_per_Renewable_kWh",
                  "BESS_LCOS_fixed_USD_kWh","BESS_LCOS_including_charge_USD_kWh",
                  "Renewable_Captured_Price_USD_MWh"]:
        financial[label]=k[label]
    csv(out,"financial_indicators",financial)
    seasonal = []
    for season,days in DAYS.items():
        d = results[season]
        t = d.totals
        contribution = (t.Revenue - (capital()[-1]+capital()[3]/365) @ x)*days/365*npv_scale()
        seasonal.append(dict(season=season,pmax=a.pmax,Sim_ID=case_id(w),days=days,
            **dict(zip(WEIGHT_COLUMNS,w)),Installed_kW=installed,Renewable_Installed_kW=x[:2].sum(),
            BESS_Installed_kW=x[2],BESS_Installed_kWh=x[3],
            Seasonal_Market=t.Market*days,Seasonal_Subsidy=t.Subsidy*days,
            Seasonal_Renewable_kWh=t.renewable*days,Daily_Revenue=d.mean,
            Revenue_Volatility=d.sd,Grid_Congestion_Max_Pct=100*d.h.max_loading.max(),
            Tech_Losses_Total_kWh=t.loss_kw,Voltage_Deviation_Avg=t.voltage_deviation/24,
            CO2_Avoided_Tons=t.avoided_kg*days/1000,NPV_contribution=contribution))
    check(np.isclose(sum(t["NPV_contribution"] for t in seasonal),k["NPV_with_incentives"],
                     atol=1e-4),"Seasonal NPV contributions must reconcile")
    csv(out,"seasonal_indicators",seasonal)
    csv(out,"economic_case_diagnostics",[k])
    csv(out,"funding_breakdown",[
        dict(stream="Private capital",amount_usd=k["Total_Capex"],basis="Initial CAPEX"),
        dict(stream="Market remuneration",amount_usd=k["Annual_Market"],basis="Annual energy settlement"),
        *[dict(stream="Public "+label,amount_usd=k["Annual_"+label],basis="Annual service bonus")
          for label in NAMES[1:]]])
    write_json(out / "indicators.json", k)
    return k


class Experiment:
    def __init__(self, a, out, net, sets, signature):
        self.a = a
        self.out = out
        self.net = net
        self.sets = sets
        self.signature = signature
        self.refs = {}
        self.main = None
        self.annual = None

    def ref(self, s):
        if s not in self.refs:
            self.refs[s] = baseline_ac(self.net, self.sets[s], s, self.a.output_dir / "references")
        return self.refs[s]

    def run(self, w):
        a = self.a
        net = self.net
        out = self.out / "cases" / case_id(w)
        done = out / "status.json"
        if done.exists() and not a.rerun:
            old = read(done)
            if (
                old["signature"] == self.signature
                and old["valid"]
                and all((out/f).is_file() for f in ("indicators.json","annual_npv_reconciliation.csv","seasonal_indicators.csv"))
                and (not a.detail or all((out / s / "phase_results.npz").is_file() for s in DAYS))
                and all(
                    (out / s / f).is_file()
                    for s in DAYS
                    for f in (
                        "hourly_results.csv",
                        "objective_breakdown.csv",
                        "validated_dispatch.csv",
                        "AC_validation.csv",
                        "scenario_daily_revenues.csv",
                    )
                )
            ):
                print("Resuming: verified saved case. Displaying original runtime.", flush=True)
                return old
        if out.exists():
            # Preserve previous diagnostics until the new case is fully saved.
            backup = self.out / "previous" / case_id(w) / str(time.time_ns())
            backup.parent.mkdir(exist_ok=True, parents=True)
            out.rename(backup)
        start = time.perf_counter()
        stats = []
        results = {}
        valid = False
        status = "Numerical Error"
        out.mkdir(parents=True)
        try:
            if self.annual is None:
                for season in DAYS:
                    self.ref(season)
                self.annual = annual_model(net,self.sets,self.refs,self.out)
            df,ref,slices = self.annual
            fixed = net.fixed_plan
            certified = (fixed is None and a.mode=="sensitivity" and not a.no_economic_screen
                and net.zero_bound["annual_representative"]["certified"]
                and not violations(net,NS(**vars(ref),pm=np.zeros((len(df),0)),
                                         qm=np.zeros((len(df),0)),failures=[]))
                and np.max(np.hypot(ref.p,ref.q)/net.ratings)<=1+AC_TOL)
            if certified:
                fixed = np.zeros((4,len(net.sites)))
                stats.append(dict(method="Strict annual NPV upper bound for every weight",
                                  upper_bounds=net.zero_bound["annual_representative"]))
            zero = fixed is not None and np.max(fixed)<=1e-7
            if not (self.out/"electrical_sensitivity_by_zone.csv").exists():
                z = net.frame.copy()
                eligibility = service_rates(net,df,ref)
                for j,label in enumerate(NAMES[1:]):
                    z[label+"_eligibility_mean"] = np.average(eligibility[j],axis=0,weights=df.prob)
                csv(self.out,"bus_service_eligibility",z[["bus","zone","electrical_vulnerability"]+
                    [x+"_eligibility_mean" for x in NAMES[1:]]])
                z["mean_voltage_pu"] = net.M.T @ np.average(ref.v,axis=0,weights=df.prob)
                z["min_voltage_pu"] = (net.M.T @ ref.v.T).min(axis=1)
                csv(self.out,"electrical_sensitivity_by_zone",
                    z.groupby("zone")[["mean_voltage_pu","min_voltage_pu","linear_dv_pu_per_kw",
                    "electrical_vulnerability"]].agg(["mean","min","max"]).pipe(flatten).reset_index())
            private = None
            try:
                if not zero:
                    if fixed is not None:
                        private = Planner(net,df,ref,a,fixed)
                    elif self.main is None:
                        self.main = Planner(net,df,ref,a)
                for attempt in range(a.ac_retries+1):
                    planner = private if private is not None else self.main
                    log = []
                    stats.append(dict(scope="annual",attempt=attempt,solves=log))
                    if zero:
                        sol = NS(cap=fixed,op=np.zeros((5,len(df),len(net.sites))),obj=0.0,
                            lin=NS(p=ref.p,q=ref.q,v2=ref.v**2,u=np.hypot(ref.p,ref.q)/net.ratings))
                        status = "Optimal"
                    else:
                        sol,status = planner.solve(w,log)
                    if sol is None:
                        if attempt:
                            status = "AC Infeasible"
                        break
                    audit = primal_audit(a,net,df,sol)
                    stats[-1]["primal_audit"] = audit
                    if not all(np.isfinite(v) and v<1e-4 for v in audit.values()):
                        status = "Numerical Error"
                        break
                    ac = simulate(net,df,ref,sol)
                    bad = violations(net,ac)
                    annual_margin = 0.0
                    for season,sl in slices.items():
                        sub = NS(cap=sol.cap,op=sol.op[:,sl],
                            lin=NS(**{k:v[sl] for k,v in vars(sol.lin).items()}))
                        d,r = self.sets[season],self.refs[season]
                        sub.obj = scheduled_daily_margin(net,d,r,sub,w)
                        annual_margin += sub.obj*DAYS[season]/365
                        acs = slice_ac(ac,sl)
                        bs = [[t-sl.start,*rest] for t,*rest in bad if sl.start<=t<sl.stop]
                        dest = out/season if not bad else out/("attempt_"+str(attempt))/season
                        h = diagnostic(net,d,r,sub,acs,dest,w,bs,a.detail or tuple(w)==BASE)
                        if not bad:
                            result = operation(net,d,r,sub,acs,dest,w,h)
                            result.cap = sol.cap
                            results[season] = result
                    check(np.isclose(annual_margin*npv_scale(),sol.obj,atol=1e-3,rtol=1e-8),
                          "Annual solver NPV does not reconcile with seasonal scheduled margins")
                    if not bad:
                        k = indicators(a,net,results,w,out)
                        measured = k["NPV_with_incentives"]
                        inv,dep,res,om,disc,_ = capital()
                        x = sol.cap.sum(axis=1)
                        present = dict(initial_capex=float(x@inv[:,0]),replacement_pv=float((x@inv[:,1:])@disc[1:]),
                            residual_pv=float((x@res)@disc),depreciation_tax_shield_pv=float((x@dep)@disc*TAX),
                            operating_cost_after_tax_pv=float(x@om*disc[1:].sum()*(1-TAX)),
                            market_after_tax_pv=float(k["Annual_Market"]*disc[1:].sum()*(1-TAX)),
                            incentive_after_tax_pv=float(k["Annual_Subsidy"]*disc[1:].sum()*(1-TAX)))
                        recon = (-present["initial_capex"]-present["replacement_pv"]+present["residual_pv"]
                            +present["depreciation_tax_shield_pv"]-present["operating_cost_after_tax_pv"]
                            +present["market_after_tax_pv"]+present["incentive_after_tax_pv"])
                        check(np.isclose(recon,measured,atol=1e-4),"Measured NPV reconciliation failed")
                        csv(out,"annual_npv_reconciliation",[dict(solver_scheduled_npv=sol.obj,
                            seasonal_scheduled_npv=annual_margin*npv_scale(),measured_npv=measured,
                            meter_difference=measured-sol.obj,reconstructed_measured_npv=recon,**present)])
                        if tuple(w)==BASE:
                            draw_network(net,out,sol.cap)
                        status = ("Certified zero" if certified else
                            ("AC-corrected "+status if attempt else status))+" and AC Feasible"
                        if net.fixed_plan is not None:
                            status = "Fixed diagnostic: "+status
                        valid = True
                        break
                    status = "AC Infeasible"
                    if ac.failures or attempt==a.ac_retries or zero:
                        break
                    # Keep valid linear separation cuts; never reuse case-specific AC cuts.
                    if private is None:
                        private,self.main = self.main,None
                    if not private.correct(sol.lin,ac):
                        break
            finally:
                if private is not None:
                    private.lp.close()
        except Exception as error:
            write_json(out / "error.json", dict(error=repr(error)))
            raise
        finally:
            elapsed = time.perf_counter() - start
            rec = dict(
                weights=w,
                signature=self.signature,
                status=status,
                valid=valid,
                seconds=elapsed,
                validated_seasons=list(results),
            )
            write_json(
                out / "solver_statistics.json", dict(**rec, backend=a.solver, objective_units="25-year real after-tax NPV (USD)", iterations=stats)
            )
            write_json(done, rec)
        return rec


def flatten(df):
    df.columns = ["_".join(c) for c in df.columns]
    return df


# ----------------- Manuscript filenames and standalone previews -------------
# Portuguese column identifiers below are literal LaTeX keys from the paper.
def baseline_figures(out, a):
    folder = out / "cases" / case_id(BASE)
    if not (folder / "status.json").exists() or not read(folder / "status.json")["valid"]:
        return
    for season in ["annual",*DAYS]:
        plot_baseline_period(folder,out/"sources"/season,season,a)
    plot_baseline_period(folder,out/"sources",a.season,a)


def plot_baseline_period(folder,source,s,a):
    source.mkdir(parents=True, exist_ok=True)
    if s=="annual":
        raw = pd.concat([pd.read_csv(folder/season/"hourly_results.csv").assign(
            prob=lambda t:t.prob*days/365) for season,days in DAYS.items()],ignore_index=True)
    else:
        raw = pd.read_csv(folder / s / "hourly_results.csv")
    h = (
        raw.select_dtypes("number")
        .multiply(raw.prob, axis="index")
        .groupby(raw.hour)
        .sum(min_count=1)
        .reset_index(drop=True)
    )
    h["V_min"] = raw.groupby("hour").V_min.min()
    h["V_max"] = raw.groupby("hour").V_max.max()
    t = h["Hora"] = np.arange(24)
    mix = pd.DataFrame(dict(Hora=t, PV_Total=h.PV, Wind_Total=h.Wind, Grid_Power=h.Grid_Power))
    bess = pd.DataFrame(
        dict(Hora=t, Bess_Charge=h.Charge, Bess_Discharge=h.Discharge, Bess_SoC_Pct=h.SoC_Pct)
    )
    load = pd.DataFrame(dict(Hora=t, Carga_Total=h.Load, Preco_LMP=h.Price))
    vr = h[["Hora", "V_max", "V_mean", "V_min"]]
    rev = h[["Hora"] + NAMES].rename(columns={"Market": "Energy", "Grid": "DRV", "Spatial": "LSRV"})
    for key, df in (("bess", bess), ("mix", mix), ("load", load), ("voltage", vr), ("revenue", rev)):
        atomic_csv(df, source / ARTICLE_CSV[key])
    shutil.copy2(folder / "DER_BUS.png", source / "DER_BUS.png")
    vector = a.vector
    render_hourly(t, bess, mix, load, vr, rev, source, vector)


def render_hourly(t, bess, mix, load, vr, rev, source, vector):

    ticks = [0, 3, 6, 9, 12, 15, 18, 21, 23]
    with plt.rc_context(
        {
            "font.family": "serif",
            "font.size": 11,
            "axes.grid": True,
            "grid.linestyle": "--",
            "grid.alpha": 0.35,
            "axes.axisbelow": True,
        }
    ):
        fig, ax = plt.subplots(figsize=(8.0, 3.5))
        ax.bar(t, -bess["Bess_Charge"], color="#b30000", label="Charge", width=0.8)
        bottom = np.zeros(len(t))
        for vals, col, label in [
            (mix["PV_Total"], "#ffcc00", "PV"),
            (mix["Wind_Total"], "#009900", "Wind"),
            (bess["Bess_Discharge"], "#e68a00", "Discharge"),
            (mix["Grid_Power"], "#666666", "Grid"),
        ]:
            ax.bar(t, vals, bottom=bottom, color=col, label=label, width=0.8)
            bottom += np.asarray(vals)
        ax.plot(t, load["Carga_Total"], color="black", lw=2, label="Load")
        ay = ax.twinx()
        ay.grid(False)
        ay.plot(t, bess["Bess_SoC_Pct"], color="purple", lw=2, ls=":", label="SoC")
        ay.set_ylabel("SoC (%)")
        ay.set_ylim(0, 115)
        ax.set(xlabel="Hour of the Day", ylabel="Power (kW)", xlim=(-0.5, 23.5), xticks=ticks)
        a, b = ax.get_legend_handles_labels()
        c, d = ay.get_legend_handles_labels()
        ax.legend(
            a + c,
            b + d,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=7,
            frameon=False,
            fontsize=9,
        )
        save_plot(fig, source / "Figure_05_Dispatch.png", vector=vector)
        fig, ax = plt.subplots(figsize=(8, 3.25))
        for col, label, color, marker, ls in [
            ("V_max", r"$V_{max}$", "blue", "o", "-"),
            ("V_mean", r"$V_{mean}$", "black", None, "--"),
            ("V_min", r"$V_{min}$", "red", "s", "-"),
        ]:
            ax.plot(t, vr[col], label=label, color=color, marker=marker, ls=ls, lw=1.6, ms=3)
        ax.set(xlabel="Hour of the Day", ylabel="Voltage (p.u.)", xlim=(0, 23), xticks=ticks)
        # Do not clip new results if they are outside the old zoom.
        if vr.V_min.min() >= 1.014 and vr.V_max.max() <= 1.022:
            ax.set_ylim(1.014, 1.022)
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3, frameon=False)
        save_plot(fig, source / "Figure_06_Voltage.png", vector=vector)
        fig, ax = plt.subplots(figsize=(8, 3.25))
        labels = ["Market", "Capacity", "Environmental", "Grid", "Spatial Equity"]
        cols = ["Energy", "Capacity", "Environmental", "DRV", "LSRV"]
        colors = ["#b3ffff", "#ffd199", "#99e699", "#cccccc", "#d9b3d9"]
        ax.stackplot(t, *[rev[c] for c in cols], labels=labels, colors=colors)
        ax.set(xlabel="Hour of the Day", ylabel="Revenue ($)", xlim=(0, 23), xticks=ticks)
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=5, frameon=False, fontsize=9)
        save_plot(fig, source / "Figure_07_Revenue.png", vector=vector)
        # Figure 8 uses hardcoded percentages in the submitted LaTeX file.
        totals = rev[cols].sum()
        grand = float(totals.sum())
        if grand <= 0 or (totals < 0).any():
            csv(
                source,
                "Figure_08_Revenue_Share",
                pd.DataFrame(
                    dict(Component=cols, Daily_Revenue_USD=totals.values, Share_Pct=np.nan)
                ),
            )
            fig, ax = plt.subplots(figsize=(6, 3))
            ax.axis("off")
            ax.text(0.5, 0.5, "Revenue shares undefined", ha="center")
            save_plot(fig, source / "Figure_08_Revenue_Share.png", vector=vector)
            (source / "Figure_08_Revenue_Share.tex").unlink(missing_ok=True)
            return
        pct = totals / grand * 100
        pie_labels = ["Market", "Capacity", "Environmental", "Grid", "Spatial Equity"]
        atomic_csv(
            pd.DataFrame(
                {
                    "Component": pie_labels,
                    "Daily_Revenue_USD": totals.values,
                    "Share_Pct": pct.values,
                }
            ),
            source / "Figure_08_Revenue_Share.csv",
        )
        # Make rounded percentages sum exactly to 100.0.
        p = np.floor(pct.values * 10).astype(int)
        remainder = 1000 - int(p.sum())
        for i in np.argsort(-(pct.values * 10 - p))[:remainder]:
            p[i] += 1
        pie_values = [f"{x/10:.1f}/{name}" for x, name in zip(p, pie_labels)]
        pie_content = ",\n".join(pie_values)
        atomic_text(source / "Figure_08_Revenue_Share.tex", pie_content + "\n")
        fig, ax = plt.subplots(figsize=(6.3, 4.7))
        wedges, *_ = ax.pie(
            totals,
            colors=["#80ffff", "#ffc080", "#80df80", "#bfbfbf", "#d8a0d8"],
            startangle=0,
            counterclock=False,
            autopct="%1.1f%%",
            wedgeprops={"width": 0.60},
        )
        ax.text(0, 0, "TOTAL", ha="center", va="center", weight="bold")
        ax.legend(wedges, pie_labels, loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
        save_plot(fig, source / "Figure_08_Revenue_Share.png", vector=vector)
    return pie_content, vr


def surface_options(args):
    options = {}
    if args.surface_config:
        options = json.loads(Path(args.surface_config).read_text(encoding="utf-8"))
        unknown = set(options) - set(SURFACES)
        if unknown:
            raise ValueError(f"Unknown figure names in surface-config: {sorted(unknown)}")
    return options


def render_sensitivity_figures(df, out, args):
    source = out / "sources"
    overrides = surface_options(args)
    actual = {}
    source.mkdir(exist_ok=True, parents=True)
    for suffix, (metric, xcol, ycol, kind, label) in SURFACES.items():
        opt = overrides.get(suffix, {})
        metric = opt.get("metric", metric)
        kind = opt.get("kind", kind)
        if metric not in df:
            raise ValueError(f"Missing indicator column {metric}")
        if kind not in ("surface", "contour"):
            raise ValueError(f"Unknown plot type {kind}")
        xcol = opt.get("x", xcol)
        ycol = opt.get("y", ycol)
        if xcol == ycol or xcol not in WEIGHT_COLUMNS or ycol not in WEIGHT_COLUMNS:
            raise ValueError(f"Invalid plot axes: {xcol}, {ycol}")
        filters = {c: args.surface_fixed for c in WEIGHT_COLUMNS if c not in (xcol, ycol)}
        filters.update(opt.get("fixed", {}))
        if set(filters) != (set(WEIGHT_COLUMNS) - {xcol, ycol}):
            raise ValueError(f"{suffix}: filters must be the two non-axis weights")
        sub = df.copy()
        for c, val in filters.items():
            sub = sub[np.isclose(sub[c], float(val), rtol=0, atol=1e-7)]
        requested = sub[[xcol, ycol, metric]].copy()
        sub = requested.dropna()
        if sub.duplicated([xcol, ycol]).any():
            raise ValueError("Repeated slice coordinates")
        if (
            min(sub[xcol].nunique(), sub[ycol].nunique()) < 2
            or len(sub) != df[xcol].nunique() * df[ycol].nunique()
        ):
            # Preserve references without interpolating over missing cases.
            for ext in [".png", ".csv", "_mesh.csv", ".svg", ".pdf"]:
                (source / ("3D_Plot_" + suffix + ext)).unlink(missing_ok=True)
            if requested.empty:
                actual[suffix] = {"skipped": "No grid points for this slice", "fixed": filters}
                continue
            actual[suffix] = {"kind": "observations only", "fixed": filters, "valid": len(sub)}
            atomic_csv(requested, source / f"3D_Plot_{suffix}.csv")
            fig, ax = plt.subplots(figsize=(7, 5))
            missing = requested[requested[metric].isna()]
            if not missing.empty:
                ax.scatter(
                    missing[xcol], missing[ycol], marker="x", color="gray", label="Not applicable"
                )
                ax.legend(loc="upper left", bbox_to_anchor=(0, -0.15), frameon=False)
            if not sub.empty:
                dots = ax.scatter(sub[xcol], sub[ycol], s=75, c=sub[metric], cmap="RdYlGn")
                fig.colorbar(dots, ax=ax, label=label)
            ax.set(
                xlabel=WEIGHT_LABELS[xcol],
                ylabel=WEIGHT_LABELS[ycol],
                title=label + " | Observed points",
                xlim=(-0.06, 1.06),
                ylim=(-0.06, 1.06),
            )
            save_plot(fig, source / f"3D_Plot_{suffix}.png", vector=args.vector)
            continue
        xi = np.linspace(sub[xcol].min(), sub[xcol].max(), 100)
        yi = np.linspace(sub[ycol].min(), sub[ycol].max(), 100)
        X, Y = np.meshgrid(xi, yi)
        method = opt.get("interpolation", args.interpolation)
        if method not in ("linear", "cubic", "nearest"):
            raise ValueError(f"Unsupported interpolation {method}")
        Z = griddata((sub[xcol], sub[ycol]), sub[metric], (X, Y), method=method)
        if not np.isfinite(Z).all():
            raise RuntimeError(f"{suffix}: non-finite interpolation")
        # Cubic interpolation may overshoot real samples; clip to observed range.
        Z = np.clip(Z, sub[metric].min(), sub[metric].max())
        actual[suffix] = {
            "metric": metric,
            "x": xcol,
            "y": ycol,
            "kind": kind,
            "fixed": filters,
            "interpolation": method,
            "sample_count": len(sub),
            "mesh_size": 100,
        }
        atomic_csv(sub, source / f"3D_Plot_{suffix}.csv")
        atomic_csv(
            pd.DataFrame({xcol: X.ravel(), ycol: Y.ravel(), metric: Z.ravel()}),
            source / f"3D_Plot_{suffix}_mesh.csv",
        )
        vmin, vmax = float(Z.min()), float(Z.max())
        if np.isclose(vmin, vmax):
            spread = max(0.5, abs(vmin) * 0.01)
            vmin -= spread
            vmax += spread
        with plt.rc_context(
            {
                "font.family": "DejaVu Sans",
                "font.size": 11,
                "axes.labelweight": "bold",
                "axes.linewidth": 0.7,
            }
        ):
            if kind == "surface":
                fig = plt.figure(figsize=(8.2, 6.7))
                ax = fig.add_subplot(111, projection="3d")
                # Match the published perspective: X extends to the right,
                # Y extends to the upper left. Some monotonic efficiency figures
                # used opposite axis directions (seen in the PDF).
                ax.view_init(elev=30, azim=-135)
                if suffix in ("Score_Incentivized_Carbon_Cost", "Score_Subsidy_Intensity"):
                    ax.invert_xaxis()
                    ax.invert_yaxis()
                obj = ax.plot_surface(
                    X,
                    Y,
                    Z,
                    cmap="RdYlGn",
                    vmin=vmin,
                    vmax=vmax,
                    rcount=100,
                    ccount=100,
                    linewidth=0,
                    antialiased=True,
                    shade=False,
                )
                ax.set_xlabel(WEIGHT_LABELS[xcol])
                ax.set_ylabel(WEIGHT_LABELS[ycol])
                ax.set_xticks(np.linspace(xi.min(), xi.max(), 6))
                ax.set_yticks(np.linspace(yi.min(), yi.max(), 6))
                for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
                    axis.pane.set_facecolor("white")
                    axis.pane.set_edgecolor("#dddddd")
                cb = fig.colorbar(obj, ax=ax, location="left", shrink=0.65, pad=0.10, aspect=16)
                cb.set_label(label, weight="bold")
                cb.ax.yaxis.set_label_position("right")
            else:
                fig, ax = plt.subplots(figsize=(8.2, 6.7))
                levels = np.linspace(vmin, vmax, 26)
                obj = ax.contourf(X, Y, Z, levels=levels, cmap="RdYlGn", vmin=vmin, vmax=vmax)
                ax.set_xlabel(WEIGHT_LABELS[xcol])
                ax.set_ylabel(WEIGHT_LABELS[ycol])
                ax.set_xticks(np.linspace(xi.min(), xi.max(), 6))
                ax.set_yticks(np.linspace(yi.min(), yi.max(), 6))
                cb = fig.colorbar(obj, ax=ax, shrink=0.86, pad=0.05)
                cb.set_label(label, weight="bold")
                ax.set_box_aspect(1)
            save_plot(fig, source / f"3D_Plot_{suffix}.png", dpi=300, vector=args.vector)
    write_json(source / "surface_configuration.json", actual)


def export_correlation_table(df, out):
    source = out / "sources"
    metrics = [k for k, _ in TABLE5_ORDER]
    corr = (
        df[metrics + list(WEIGHT_COLUMNS)].corr(method="pearson").loc[metrics, list(WEIGHT_COLUMNS)]
    )
    atomic_csv(
        corr.rename_axis("Indicator").reset_index(), source / "Table_05_Correlation_Matrix.csv"
    )
    rows = []
    for key, label in TABLE5_ORDER:
        cells = []
        for val in corr.loc[key]:
            if pd.isna(val):
                cells.append("--")
            else:
                # Preserve article's sign-color convention; threshold is explicit.
                c = (
                    r"\cellcolor{positive (+)}"
                    if val >= 0.05
                    else (r"\cellcolor{negative (-)}" if val <= -0.05 else "")
                )
                cells.append(c + f"{val:.3f}")
        rows.append(" & ".join([label, *cells]) + r" \\")
    content = "\n".join(rows) + "\n"
    atomic_text(source / "Table_05_Correlation_Matrix.tex", content)
    return content


# --------------------- Statistics and common normalization ------------------
def article_aliases(source):
    mapping = {
        "Score_ROI_25y_Pct": "Score_ROI_10y_Pct",
        "Score_Spatial_Equity_Pct": "Score_Social_Equity_Pct",
        "Score_Incentive_Gini": "Score_Gini_Incentivo",
    }
    for name, legacy in mapping.items():
        for ext in (".png", ".csv", "_mesh.csv", ".pdf", ".svg"):
            src = source / ("3D_Plot_" + name + ext)
            dst = source / ("3D_Plot_" + legacy + ext)
            if src.exists():
                shutil.copy2(src, dst)
            else:
                dst.unlink(missing_ok=True)
    write_json(
        source / "legacy_aliases.json",
        dict(aliases=mapping, note="Filenames only. ROI is 25 years and LSRV is spatial."),
    )


def sensitivity(d, out, step):
    metrics = METRICS + [
        "GLOBAL_PERFORMANCE_INDEX",
        "GPI_original",
        "Daily_Subsidy",
        "Annual_Subsidy",
        "Installed_kW",
    ]
    deltas = []
    for w in WEIGHT_COLUMNS:
        other = [v for v in WEIGHT_COLUMNS if v != w]
        f = d.sort_values(other + [w]).reset_index(drop=True)
        diff = f.groupby(other)[metrics + [w]].diff()
        mask = np.isclose(diff[w], step)
        z = f.loc[mask, WEIGHT_COLUMNS].copy()
        z["changed"] = w
        z["from_weight"] = z[w] - step
        z[metrics] = diff.loc[mask, metrics] / step
        z["delta_public_usd_year"] = diff.loc[mask, "Annual_Subsidy"]
        z["GPI_per_additional_USD"] = diff.loc[
            mask, "GLOBAL_PERFORMANCE_INDEX"
        ] / z.delta_public_usd_year.where(z.delta_public_usd_year > 1e-7)
        deltas.append(z)
    m = pd.concat(deltas, ignore_index=True)
    csv(out, "marginal_sensitivity", m)
    csv(
        out,
        "subsidy_marginal_efficiency",
        m[
            WEIGHT_COLUMNS
            + ["changed", "from_weight", "delta_public_usd_year", "GPI_per_additional_USD"]
        ],
    )
    sat = []
    for w in WEIGHT_COLUMNS:
        other=[k for k in WEIGHT_COLUMNS if k!=w]
        f=d.sort_values(other+[w]).reset_index(drop=True)
        prev=f.groupby(other).shift()
        for i in f.index[np.isclose(f[w]-prev[w],step)]:
            sat.append(dict(**f.loc[i,WEIGHT_COLUMNS].to_dict(), changed=w,
                            from_weight=prev.loc[i,w],
                            same_site_technology_capacity=f.loc[i,"capacity_fingerprint"]==prev.loc[i,"capacity_fingerprint"],
                            delta_installed_kw=f.loc[i,"Installed_kW"]-prev.loc[i,"Installed_kW"],
                            delta_annual_subsidy=f.loc[i,"Annual_Subsidy"]-prev.loc[i,"Annual_Subsidy"],
                            delta_CO2_t=f.loc[i,"CO2_Avoided_Tons_Year"]-prev.loc[i,"CO2_Avoided_Tons_Year"],
                            delta_GPI=f.loc[i,"GLOBAL_PERFORMANCE_INDEX"]-prev.loc[i,"GLOBAL_PERFORMANCE_INDEX"]))
    pareto=[]
    for i,row in d.iterrows():
        comparable=d[["Annual_Subsidy","CO2_Avoided_Tons_Year","Tech_Losses_Total_kWh",
                      "NPV_with_incentives"]].to_numpy(float)
        test=comparable*np.array([1,-1,1,-1])
        target=test[d.index.get_loc(i)]
        dominated=np.any(np.all(test<=target+1e-7,axis=1)&np.any(test<target-1e-7,axis=1))
        pareto.append(dict(Sim_ID=row.Sim_ID,pareto_efficient=not bool(dominated),
            Annual_Subsidy=row.Annual_Subsidy,CO2_Avoided_Tons_Year=row.CO2_Avoided_Tons_Year,
            Tech_Losses_Total_kWh=row.Tech_Losses_Total_kWh,NPV_with_incentives=row.NPV_with_incentives))
    csv(out,"pareto_policy_cases",pareto)
    csv(out,"weight_saturation",sat,cols=WEIGHT_COLUMNS+["changed","from_weight","same_site_technology_capacity",
        "delta_installed_kw","delta_annual_subsidy","delta_CO2_t","delta_GPI"])
    x = m.loc[m.changed == "W_Spatial", "Revenue_Volatility"].dropna()
    write_json(
        out / "spatial_risk.json",
        dict(
            n=len(x),
            negative=int((x < -1e-8).sum()),
            positive=int((x > 1e-8).sum()),
            mean_change_per_weight=x.mean(),
            interpretation="Adjacent differences at fixed other weights, not dual prices.",
        ),
    )


def bootstrap(d, folder, out, design):
    # Resample paired day counts conditional on the fixed cluster representatives.
    # The same counts are used across ALL weight rows in each replicate.
    # Fixed decisions, representatives and within-cluster payoffs. This is
    # Monte Carlo sampling uncertainty only, not population inference.
    rng = np.random.default_rng(design["seed"])
    historical = isinstance(design["raw_scenarios"],dict)
    scope = "Stratified paired annual day counts, fixed designs and representatives"
    mean = np.zeros((len(d),500))
    second = mean.copy()
    for season,days in DAYS.items():
        records = [pd.read_csv(folder/"cases"/case/season/"scenario_daily_revenues.csv")
                   for case in d.Sim_ID]
        prob = records[0].prob.to_numpy()
        check(all(np.allclose(t.prob,prob) for t in records),"Inconsistent scenario probabilities")
        n = design["raw_scenarios"][season] if historical else design["raw_scenarios"]
        counts = rng.multinomial(n,prob/prob.sum(),size=500)/n
        revenue = np.stack([t.revenue for t in records])
        mean += days/365*(revenue @ counts.T)
        second += days/365*((revenue**2) @ counts.T)
    sd = np.sqrt(np.maximum(0,second-mean**2))
    rows = []
    for label, y in [("Total_Revenue_Daily", mean), ("Revenue_Volatility", sd)]:
        y = y - y.mean(axis=0)
        for w in WEIGHT_COLUMNS:
            x = d[w].values - d[w].mean()
            denom = np.linalg.norm(x) * np.linalg.norm(y, axis=0)
            vals = (x @ y)[denom > 1e-10] / denom[denom > 1e-10]
            bounds = np.quantile(vals, [0.025, 0.975]) if len(vals) else [np.nan, np.nan]
            rows.append([w, label, *bounds, len(vals), scope])
    csv(
        out,
        "bootstrap_confidence_intervals",
        rows,
        ["weight", "metric", "pearson_low", "pearson_high", "valid_replicates", "scope"],
    )


def group_results(a, folder, design):
    if design.get("fixed_plan") is not None:
        return None  # Never mix prescribed investments into optimized comparisons.
    rows = []
    statuses = []
    grid = design["weights"]
    for w in itertools.product(grid, repeat=4):
        case = folder / "cases" / case_id(w)
        if not (case / "status.json").exists():
            continue
        status = read(case / "status.json")
        check(status["signature"] == design["signature"], "Inconsistent case fingerprint")
        statuses.append(
            dict(
                zip(WEIGHT_COLUMNS, w),
                valid=status["valid"],
                status=status["status"],
                seconds=status["seconds"],
            )
        )
        if status["valid"]:
            rows.append(read(case / "indicators.json"))
    csv(folder, "case_status", statuses)
    if not rows:
        return None
    d = pd.DataFrame(rows)
    for c in METRICS:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d, len(statuses) == len(grid) ** 4


SECTORS = {
    "Private_finance": ["Total_Capex","Total_Revenue_Daily","ROI_25y_Pct","LCOE_USD_kWh","Revenue_Volatility"],
    "Public_funding": ["Windfall_Profit_Index","Subsidy_Intensity","Incentivized_Carbon_Cost","Private_Investment_Leverage"],
    "Electrical": ["Grid_Congestion_Max_Pct","Tech_Losses_Total_kWh","Voltage_Deviation_Avg","Self_Sufficiency_Pct","Peak_Coincidence_Pct"],
    "Spatial": ["Spatial_Equity_Pct","Revenue_Disparity_Ratio","Incentive_Gini"],
    "Environment": ["CO2_Avoided_Tons_Year"],
}


def redundancy_groups(groups,out):
    evidence=[]
    edges=set()
    for sector,items in SECTORS.items():
        for u,v in itertools.combinations(items,2):
            votes=0
            for _,design,d in groups:
                t=d[[u,v]].dropna()
                direction=1 if (u in MAXIMIZE)==(v in MAXIMIZE) else -1
                r=t.corr().iloc[0,1] if len(t)>=3 else np.nan
                rho=t.corr(method="spearman").iloc[0,1] if len(t)>=3 else np.nan
                flag=bool(np.isfinite(r) and np.isfinite(rho) and direction*r>=.95 and direction*rho>=.95)
                votes+=int(flag)
                evidence.append(dict(season=design["season"],pmax=design["pmax"],sector=sector,
                    indicator_1=u,indicator_2=v,paired=len(t),pearson=r,spearman=rho,
                    oriented_high_corr=flag))
            if votes>=2:
                edges.add(frozenset([u,v]))
    # Complete-link grouping: every pair in a group must meet the majority test.
    consolidated={}
    for sector,items in SECTORS.items():
        buckets=[]
        for name in items:
            for group in buckets:
                if all(frozenset([name,k]) in edges for k in group):
                    group.append(name)
                    break
            else:
                buckets.append([name])
        for i,group in enumerate(buckets):
            if len(group)>1:
                consolidated[f"{sector}_{i+1}"]=group
    csv(out,"redundancy_evidence",evidence)
    write_json(out/"redundancy_groups.json",consolidated)
    return consolidated


def scoring(d, out, grouped, scope):
    d = d.copy()
    norms = []
    scores = {}
    constant = []
    for k in METRICS:
        low = d[k].min()
        high = d[k].max()
        invariant = np.isfinite(low) and np.isclose(high, low, rtol=1e-9, atol=1e-10)
        if invariant:
            constant.append(k)
        norms.append([k, low, high, k in MAXIMIZE, invariant, int(d[k].notna().sum())])
        if invariant:
            scores[k] = pd.Series(50.0, index=d.index).where(d[k].notna())
        else:
            u = (d[k] - low) / (high - low)
            scores[k] = 100 * (u if k in MAXIMIZE else 1 - u)
        d["Score_" + k] = scores[k]
    norm = pd.DataFrame(
        norms, columns=["indicator", "minimum", "maximum", "maximize", "invariant", "observed"]
    )
    csv(out, "normalization", norm)
    csv(out, "constant_indicators", norm[norm.invariant])
    scores = pd.DataFrame(scores)
    groups = {k: [k] for k in METRICS}
    if grouped:
        for label,items in grouped.items():
            for k in items:
                groups.pop(k)
            groups[label]=items
    weights = []
    for exclude in (False, True):
        sc = scores.drop(columns=constant) if exclude else scores
        sc = sc.dropna(axis=1, how="all")
        parts = {g: [i for i in items if i in sc] for g, items in groups.items()}
        parts = {g: v for g, v in parts.items() if v}
        reduced = pd.DataFrame({g: sc[v].mean(axis=1) for g, v in parts.items()}, index=d.index)
        for group, items in parts.items():
            for k in items:
                weights.append([exclude, k, group, 1 / len(items), 1 / len(parts)])
        suffix = "_exclude_constants" if exclude else ""
        d["GPI_original" + suffix] = sc.mean(axis=1)
        d["GPI_corrected" + suffix] = reduced.mean(axis=1)
        d["GPI_coverage" + suffix] = reduced.count(axis=1)
    # A no-investment case has undefined ratios; do not give it an artificial perfect rank.
    # Keep legacy available-indicator scores, but publish a fixed coverage comparable score.
    common = scores.columns[scores.notna().all(axis=0) & ~scores.columns.isin(constant)]
    comparable_groups = {g:[k for k in v if k in common] for g,v in groups.items()}
    common_parts = [scores[v].mean(axis=1) for v in comparable_groups.values() if v]
    d["GPI_common_coverage"] = len(common_parts)
    d["GLOBAL_PERFORMANCE_INDEX"] = (pd.concat(common_parts,axis=1).mean(axis=1)
                                      if common_parts else np.nan)
    d["GPI_available_case"] = d.GPI_corrected
    active=[(g,v) for g,v in comparable_groups.items() if v]
    csv(out,"GPI_primary_weights",[[g,k,1/len(v),1/len(active)] for g,v in active for k in v],
        ["sector","indicator","internal_weight","external_weight"])
    csv(
        out,
        "GPI_weights",
        weights,
        ["exclude_constants", "indicator", "sector", "internal_weight", "external_weight"],
    )
    write_json(
        out / "GPI_method.json",
        dict(
            scope=scope,
            combined=grouped,
            primary="Common complete nonconstant columns only; no score if none. Equal group weights.",
            missing="N/A excluded and available weights renormalized per row. Compare coverage before ranking.",
            constant="50 or excluded in legacy scores; primary GPI uses common nonconstant indicators",
            interpretation="Original means 18 corrected individual KPIs without grouping, not the obsolete V1 equations.",
        ),
    )
    return d


def report_group(a, d, folder, out, design):
    out.mkdir(parents=True, exist_ok=True)
    source = out / "sources"
    source.mkdir(exist_ok=True)
    csv(out, "indicators", d)
    metrics = METRICS + [
        "GLOBAL_PERFORMANCE_INDEX",
        "GPI_original",
        "GPI_corrected_exclude_constants",
    ]
    for method in ("pearson", "spearman"):
        corr = d[metrics + WEIGHT_COLUMNS].corr(method=method)
        csv(
            out,
            method + "_correlation",
            corr.loc[metrics, WEIGHT_COLUMNS].rename_axis("metric").reset_index(),
        )
        csv(
            out,
            method + "_between_indicators",
            corr.loc[METRICS, METRICS].rename_axis("metric").reset_index(),
        )
    export_correlation_table(d, out)
    sensitivity(d, out, design["step"])
    bootstrap(d, folder, out, design)
    if len(d) > 1:
        render_sensitivity_figures(d, out, a)
        article_aliases(source)
        # Raw plots include metrics without a corresponding surface in the paper.
        fig, axes = plt.subplots(6, 3, figsize=(13, 17))
        for k, ax in zip(METRICS, axes.flat):
            for w in WEIGHT_COLUMNS:
                line = d.groupby(w)[k].mean()
                ax.plot(line.index, line.values, marker=".", label=w)
            ax.set_title(k.replace("_", " "), fontsize=9)
            ax.grid(alpha=0.2)
        axes[0, 0].legend(fontsize=7)
        fig.tight_layout()
        save_plot(fig, source / "all_indicators.png", 160)


def aggregate(a):
    groups = []
    signature = None
    root = a.output_dir
    out = root / "aggregate"
    out.mkdir(exist_ok=True, parents=True)
    for path in sorted(root.glob("*/pmax_*/experimental_design.json")):
        design = read(path)
        folder = path.parent
        item = group_results(a, folder, design)
        if not item or not item[1]:
            continue
        if signature is None:
            signature = design["common"]
        check(signature == design["common"], "Do not aggregate different experiments")
        groups.append((folder, design, item[0]))
    check(groups, "No completed factorial set found. Run sensitivity first.")
    grouped = redundancy_groups(groups,out)

    scope = (
        "All 3 annual factorial sets" if len(groups) == 3 else f"Provisional: {len(groups)} complete sets"
    )
    scored = scoring(pd.concat([g[2] for g in groups], ignore_index=True), out, grouped, scope)
    csv(out, "all_indicators", scored)
    for col, other, label in [("pmax", "season", "penetration")]:
        csv(
            out,
            label + "_comparison",
            scored.groupby([col, other])[
                METRICS + ["GLOBAL_PERFORMANCE_INDEX", "Installed_kW", "Annual_Subsidy"]
            ]
            .agg(["mean", "std", "count"])
            .pipe(flatten)
            .reset_index(),
        )
    seasonal = pd.concat([pd.read_csv(folder/"cases"/case/"seasonal_indicators.csv")
                          for folder,design,d in groups for case in d.Sim_ID],ignore_index=True)
    csv(out,"all_seasonal_indicators",seasonal)
    seasonal_metrics = [c for c in seasonal.select_dtypes("number").columns
                        if c not in WEIGHT_COLUMNS and c not in ("days","pmax")]
    csv(out,"seasonal_comparison",seasonal.groupby(["season","pmax"])[seasonal_metrics]
        .agg(["mean","std","count"]).pipe(flatten).reset_index())
    for folder, design, _ in groups:
        subset = scored[(scored.season == design["season"]) & (scored.pmax == design["pmax"])].copy()
        report_group(a, subset, folder, out / design["season"] / folder.name, design)
    print(scope, "| Consolidated indicator groups:", grouped)


# ------------------------ Command line and checkpoints ----------------------
def options(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--mode",
        choices=["baseline", "sensitivity", "figures_only", "aggregate", "diagnostics"],
        default="baseline",
    )
    p.add_argument("--season", choices=["annual",*DAYS], default="annual",
                   help="Baseline figure display only; all seasons always enter planning")
    p.add_argument("--pmax", choices=["0.25", "0.50", "0.5", "unlimited"], default="0.25")
    p.add_argument(
        "--data-dir",
        type=Path,
        default=ROOT.parent / "Iowa_Distribution_Test_Systems" / "OpenDSS Model" / "OpenDSS Model",
    )
    p.add_argument("--output-dir", type=Path, default=ROOT / "results_v2_4")
    p.add_argument("--weight-step", type=float, default=0.25)
    p.add_argument("--bess-min-hours",type=float,default=1.0)
    p.add_argument("--bess-max-hours",type=float,default=8.0)
    p.add_argument("--no-economic-screen",action="store_true",help="Force full planning LP/MILP for sensitivity")
    p.add_argument("--preserve-extremes",action="store_true",
                   help="Keep peak-load and peak-price historical days as singleton clusters")
    p.add_argument("--fixed-plan",type=Path,help="Diagnostic only: fixed bus-level capacities CSV")
    p.add_argument("--n-scenarios", type=int, default=5)
    p.add_argument("--raw-scenarios", type=int, default=1000)
    p.add_argument("--uncertainty", type=float, default=0.10)
    for k in ["load", "solar", "wind"]:
        p.add_argument("--sigma-" + k, type=float)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--zones", type=int, choices=[2, 3, 4], default=3)
    p.add_argument(
        "--time-limit",
        type=float,
        default=300,
        help="Seconds per stochastic solve including separation",
    )
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--ac-retries", type=int, default=2)
    p.add_argument(
        "--detail", action="store_true", help="Save phase NPZ files for every case (large)"
    )
    p.add_argument(
        "--solver",
        choices=["cplex", "highs"],
        default="cplex",
        help="HiGHS is an explicit diagnostic alternative",
    )
    p.add_argument(
        "--test-price",
        type=float,
        help="Synthetic test price in 2022 USD/MWh, only if no price input exists",
    )
    p.add_argument("--eia-dir", type=Path, help="Rebuild regional shapes from the two EIA files")
    p.add_argument(
        "--weights",
        nargs=4,
        type=float,
        metavar=("GRID", "CAP", "SPATIAL", "ENV"),
        help="One selected grid case in sensitivity mode",
    )
    p.add_argument(
        "--limit", type=int, help="Limit the number of grid points visited in sensitivity mode"
    )
    p.add_argument("--rerun", action="store_true")
    p.add_argument("--vector", action="store_true")
    p.add_argument("--surface-fixed", type=float, default=0.25)
    p.add_argument("--surface-config", type=Path)
    p.add_argument("--interpolation", choices=["linear", "nearest", "cubic"], default="linear")
    a = p.parse_args(argv)
    if a.pmax == "0.5":
        a.pmax = "0.50"
    a.sigma = np.array(
        [a.uncertainty if x is None else x for x in (a.sigma_load, a.sigma_solar, a.sigma_wind)]
    )
    check(
        np.isfinite(a.sigma).all() and min(a.sigma) >= 0 and 0 < a.n_scenarios <= a.raw_scenarios,
        "Invalid scenario inputs",
    )
    check(
        a.time_limit > 0
        and a.threads > 0
        and a.ac_retries >= 0
        and (a.limit is None or a.limit > 0),
        "Invalid limits",
    )
    check(
        0 < a.weight_step <= 1
        and np.isclose(round(1 / a.weight_step) * a.weight_step, 1, rtol=0, atol=1e-9)
        and np.isclose(a.weight_step * 10000, round(a.weight_step * 10000), rtol=0, atol=1e-9),
        "Weight step must divide one and use at most four decimals",
    )
    check(0 < a.bess_min_hours <= a.bess_max_hours and np.isfinite(a.bess_max_hours),
          "Invalid BESS duration envelope")
    check(a.fixed_plan is None or a.mode=="baseline","Fixed plan is a diagnostic baseline only")
    a.output_dir = a.output_dir.resolve()
    a.data_dir = a.data_dir.resolve()
    return a


def local_report(a, out, design):
    baseline_figures(out, a)
    item = group_results(a, out, design)
    if not item:
        print("No optimized grid results (fixed diagnostic is excluded)." if design.get("fixed_plan") else "No valid grid results for this configuration.")
        return
    d, complete = item
    scored = scoring(d, out, False, "Provisional within set. Use aggregate for common scores.")
    report_group(a, scored, out, out, design)
    print(f"{len(scored)} valid grid cases. Grid processed: {complete}")


def storage_upper_bound(a,df):
    """Relaxed daily LP per 1 kW of battery power; no network or exclusivity.
    This is an upper bound, not a physically validated dispatch.
    """
    T=len(df)
    n=T
    I=sp.eye(T,format="csr")
    lag=np.arange(T)-1
    lag[::24]+=24
    D=I-sp.csr_matrix((np.ones(T),(np.arange(T),lag)),shape=(T,T))
    one=sp.csr_matrix(np.ones((T,1)))
    A=sp.bmat([[I,I,None,None],[None,None,I,-SOC_MAX*one],
                [None,None,-I,SOC_MIN*one]],format="csr")
    eq=sp.bmat([[-ETA*I,I/ETA,D,sp.csr_matrix((T,1))]],format="csr")
    unit=capital()[-1]+capital()[3]/365
    day_weight=float(df.prob.sum()/24)
    price=(df.price*df.prob).to_numpy()
    c=np.r_[price,-price,np.zeros(T),unit[3]*day_weight]
    r=linprog(c,A_ub=A,b_ub=np.r_[np.ones(T),np.zeros(2*T)],A_eq=eq,b_eq=np.zeros(T),
              bounds=[(0,1)]*(2*T)+[(0,a.bess_max_hours)]*T+
                     [(a.bess_min_hours,a.bess_max_hours)],method="highs")
    if not r.success:
        return dict(status=r.message,upper_margin=None)
    ch,dis=r.x[:T],r.x[T:2*T]
    revenue=float(price@(dis-ch))
    cost=float((unit[2]+unit[3]*r.x[-1])*day_weight)
    return dict(status="optimal relaxed",upper_margin=revenue-cost,
                market_net_usd_per_kw=revenue,equivalent_cost_usd_per_kw=cost,
                market_purchase_usd_per_kw=float(price@ch),
                market_sales_usd_per_kw=float(price@dis),
                energy_kwh_per_kw=float(r.x[-1]),charge_kwh_per_kw=float(df.prob@ch),
                discharge_kwh_per_kw=float(df.prob@dis))


def economic_diagnostics(a,net,sets,out):
    """Standalone renewable economics, not a claim of guaranteed electricity sales."""
    inv,dep,res,om,disc,cost=capital()
    rows=[]
    scenarios_to_report={s:(v.prob.to_numpy()*DAYS[s],v.solar.to_numpy(),v.wind.to_numpy(),v.price.to_numpy()) for s,v in sets.items()}
    scenarios_to_report["annual_representative"]=tuple(np.concatenate([scenarios_to_report[s][i] for s in DAYS]) for i in range(4))
    if a.history is not None:
        h=a.history
        for label in list(DAYS)+["annual_historical"]:
            t=h if label=="annual_historical" else h[h.season==label]
            scenarios_to_report[label+"_observed" if label in DAYS else label]=(np.ones(len(t)),t.solar.to_numpy(),t.wind.to_numpy(),t.price_usd_mwh.to_numpy()/1000)
    for label,(w,pv,wind,price) in scenarios_to_report.items():
        days=w.sum()/24
        for i,availability in enumerate([pv,wind]):
            gen=w@availability
            market=w@(availability*np.maximum(price,0))
            eq_cost=(cost[i]+om[i]/365)*days
            rows.append(dict(scope=label,technology=ASSET_NAMES[i],hours=w.sum(),
                available_kwh_per_kw=gen,capacity_factor=gen/w.sum(),
                captured_signed_usd_mwh=1000*ratio(w@(availability*price),gen),
                market_optional_curtailment_usd_per_kw=market,
                maximum_bonus_usd_per_kw=ALPHA*market,
                equivalent_cost_usd_per_kw=eq_cost,
                equivalent_break_even_usd_mwh=1000*ratio(eq_cost,gen),
                upper_margin_at_full_bonus_usd_per_kw=(1+ALPHA)*market-eq_cost))
    csv(out,"economic_diagnostics",rows)
    # Certificate: renewable revenue including the maximum public bonus is bounded
    # by positive LMP times available generation, and BESS receives only market LMP.
    # Summing these independent upper bounds is valid even for hybrid sites.
    storage=[]
    net.zero_bound={}
    for label,v in sets.items():
        b=storage_upper_bound(a,v)
        storage.append(dict(scope=label,**b))
        tech=[r["upper_margin_at_full_bonus_usd_per_kw"]/DAYS[label]
              for r in rows if r["scope"]==label]
        net.zero_bound[label]=dict(PV_daily_upper=tech[0],Wind_daily_upper=tech[1],
             BESS_daily_upper=b["upper_margin"],
             certified=bool(b["upper_margin"] is not None and max(*tech,b["upper_margin"]) < -1e-7))
    v=pd.concat([d.assign(prob=d.prob*DAYS[s]) for s,d in sets.items()],ignore_index=True)
    b = storage_upper_bound(a,v)
    storage.append(dict(scope="annual_representative",**b))
    tech = [r["upper_margin_at_full_bonus_usd_per_kw"] for r in rows
            if r["scope"]=="annual_representative"]
    # Compare annual revenues against annual cost once. A winter-only negative
    # margin cannot certify that a shared annual investment is unprofitable.
    bound = [*tech,b["upper_margin"]]
    factor = npv_scale()/365
    net.zero_bound["annual_representative"] = dict(
        PV_NPV_upper_per_kw=tech[0]*factor,Wind_NPV_upper_per_kw=tech[1]*factor,
        BESS_NPV_upper_per_kw=None if bound[2] is None else bound[2]*factor,
        certified=bool(bound[2] is not None and max(bound)<-1e-7),
        basis="Annual representative distribution, full incentive ceiling, relaxed network and battery")
    for season in DAYS:
        net.zero_bound[season]["usage"]="Seasonal standalone diagnostic only; never used to skip annual planning"

    if a.history is not None:
        hist=a.history
        obs=pd.DataFrame(dict(price=hist.price_usd_mwh.to_numpy()/1000,prob=np.ones(len(hist))))
        storage.append(dict(scope="annual_historical",**storage_upper_bound(a,obs)))
    csv(out,"storage_economic_diagnostics",storage)
    write_json(out/"zero_investment_upper_bounds.json",net.zero_bound)
    csv(out,"unit_costs",pd.DataFrame(dict(technology=ASSET_NAMES,capex=inv[:,0],annual_om=om,
        equivalent_capital_usd_per_hour=cost/24,equivalent_total_usd_per_hour=(cost+om/365)/24,
        replacement_pv_per_unit=inv[:,1:]@disc[1:],residual_pv_per_unit=res@disc,
        depreciation_tax_shield_pv_per_unit=dep@disc*TAX,
        opex_after_tax_pv_per_unit=om*disc[1:].sum()*(1-TAX),
        total_after_tax_cost_pv_per_unit=(cost+om/365)*npv_scale())))


def main(argv=None):

    a = options(argv)
    if a.mode == "aggregate":
        aggregate(a)
        return 0
    name = {"0.25": "025", "0.50": "050", "unlimited": "unlimited"}[a.pmax]
    out = a.output_dir / "annual" / ("pmax_" + name)
    info = out / "experimental_design.json"
    if a.mode == "figures_only":
        local_report(a, out, read(info))
        return 0
    check((a.data_dir / "Master.dss").is_file(), f'Missing {a.data_dir/"Master.dss"}')
    import importlib.metadata as metadata

    versions = {
        n: metadata.version(n)
        for n in ("scipy", "numpy", "pandas", "OpenDSSDirect.py", "networkx", "scikit-learn")
    }
    versions["python"] = platform.python_version()
    if a.solver == "cplex":
        import cplex

        with cplex.Cplex() as engine:
            versions["cplex"] = engine.get_version()
        print("CPLEX:", cplex.__file__, flush=True)
    # Stage computed inputs separately before touching any existing set.
    import tempfile

    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        p = profiles(a, stage)
        sets = scenarios(a, p, stage)
        files = {
            str(f.relative_to(a.data_dir)): sha256_file(f)
            for f in a.data_dir.rglob("*")
            if f.is_file()
            and f.suffix.lower() in (".dss", ".txt", ".dat")
            and not f.is_relative_to(a.output_dir)
        }
        config = dict(
            code=sha256_file(Path(__file__)),
            files=files,
            versions=versions,
            solver=a.solver,
            step=a.weight_step,
            n_scenarios=a.n_scenarios,
            raw_scenarios=DAYS if a.history is not None else a.raw_scenarios,
            seed=a.seed,
            zones=a.zones,
            sigma=None if a.history is not None else a.sigma,
            ac_retries=a.ac_retries,
            time_limit=a.time_limit,
            threads=a.threads,
            bess_duration=[a.bess_min_hours,a.bess_max_hours],
            preserve_extremes=a.preserve_extremes,
            fixed_plan=None if a.fixed_plan is None else sha256_file(a.fixed_plan),
            no_economic_screen=a.no_economic_screen,
            inputs={
                f.name: sha256_file(f)
                for f in stage.iterdir()
                if f.suffix in {".csv", ".json"} and f.name != "scenario_statistics.json"
            },
        )
        common = digest(config)
        signature = digest([common, "annual", a.pmax])
        if info.exists():
            check(
                read(info)["signature"] == signature,
                "Inputs or code changed. Choose a fresh --output-dir.",
            )
        grid = np.linspace(0, 1, round(1 / a.weight_step) + 1).round(4).tolist()
        design = dict(
            **config,
            season="annual",
            pmax=a.pmax,
            signature=signature,
            common=common,
            weights=grid,
            planned=len(grid) ** 4,
            all_sets=3 * len(grid) ** 4,
            annual_rule="Joint two-stage annual capacity and dispatch; probability = conditional day probability * season days / 365. Stationary annual cash flows over 25 years.",
            objective="Maximize 25-year after-tax NPV in real USD; CAPEX, replacements, salvage, depreciation and O&M discounted consistently.",
            billing="100% signed LMP on net injection. Four nonnegative renewable injection bonuses, each capped by 0.30/4 of positive LMP.",
            physics="AC-anchored phase LinDistFlow. No shedding or overload slack. AC Volt-VAR category B steady state.",
            volt_var=dict(voltage=VV_X, q_over_kva=VV_Y, inverter_factor=INVERTER),
        )
        out.mkdir(exist_ok=True, parents=True)
        for f in stage.iterdir():
            shutil.copy2(f, out / f.name)
        write_json(info, design)
    reference(out)
    net = network(a, out)
    net.signature = common
    net.unlimited = a.pmax=="unlimited"
    h_total=sum(len(d) for d in sets.values())
    n_sites=len(net.sites)
    write_json(out/"annual_model_size.json",dict(sites=n_sites,hours=h_total,scenarios=h_total//24,
        first_stage_variables=4*n_sites,second_stage_continuous_variables=6*n_sites*h_total,
        initial_constraints=7*n_sites*h_total+3*n_sites+(0 if net.unlimited else 1),
        note="Before separated electrical constraints and any binary disjunctions."))
    net.carbon_max = max(float(p.carbon.max()),max(float(v.carbon.max()) for v in sets.values()),1e-12)
    write_json(out/"remuneration_method.json",dict(
        market="Signed full LMP times measured net active energy",
        maximum_total_bonus=ALPHA,bonus_per_factor=ALPHA/4,
        credited_energy="min(gross renewable dispatch, positive net metered injection)",
        grid="Mean of normalized positive marginal-loss proxy and clipped maximum forward path loading",
        capacity="Highest 15 percent of no-DER load hours within each scenario (ties included)",
        spatial="Equal mean of normalized electrical distance and local dV/dP, not socioeconomic equity",
        environmental="Hourly regional carbon intensity divided by common maximum across seasons",
        note="Ex ante service proxies; actual AC loss, loading and emissions changes are separate results"))
    net.fixed_plan = None
    if a.fixed_plan is not None:
        f = pd.read_csv(a.fixed_plan)
        check(not f.bus.duplicated().any() and set(f.bus)<=set(net.sites),"Invalid fixed plan buses")
        cap = f.set_index("bus")[CAP_COLUMNS].reindex(net.sites,fill_value=0).to_numpy(float).T
        check(np.isfinite(cap).all() and cap.min()>=0,"Invalid fixed capacities")
        check(np.all(nameplate(cap)<=net.site_limit+1e-7),"Fixed plan exceeds connection envelope")
        check(np.all(cap[3]>=a.bess_min_hours*cap[2]-1e-7) and
              np.all(cap[3]<=a.bess_max_hours*cap[2]+1e-7),"Fixed plan exceeds BESS duration")
        check(a.pmax=="unlimited" or cap[:2].sum()<=float(a.pmax)*net.nominal+1e-7,"Fixed plan exceeds Pmax")
        net.fixed_plan=cap
    economic_diagnostics(a,net,sets,out)
    draw_network(net, out / "sources")
    if a.mode=="diagnostics":
        print("Diagnostics complete; no investment optimization performed.")
        return 0
    e = Experiment(a, out, net, sets, signature)
    weights = [BASE] if a.mode == "baseline" else itertools.product(grid, repeat=4)
    if a.weights:
        check(
            a.mode == "sensitivity" and all(v in grid for v in a.weights),
            "Select a point on the chosen sensitivity grid",
        )
        weights = [tuple(a.weights)]
    if a.limit:
        weights = itertools.islice(weights, a.limit)
    times = []
    invalid = 0
    try:
        for i, w in enumerate(weights, 1):
            print(i, case_id(w), flush=True)
            rec = e.run(w)
            times.append(rec["seconds"])
            invalid += int(not rec["valid"])
            print(rec["status"], f"{rec['seconds']:.2f} s", flush=True)
            write_json(
                out / "runtime_estimate.json",
                dict(
                    cases=len(times),
                    mean_seconds=np.mean(times),
                    estimated_625_hours=np.mean(times) * 625 / 3600,
                    estimated_grid_hours=np.mean(times)*len(grid)**4/3600,
                    estimated_3_sets_hours=np.mean(times)*3*len(grid)**4/3600,
                    scope="Observed integrated annual cases including AC validation; runtime depends on installations and hardware.",
                ),
            )
    finally:
        if e.main is not None:
            e.main.lp.close()
    local_report(a, out, design)
    return 2 if invalid else 0


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        raise SystemExit(main())
