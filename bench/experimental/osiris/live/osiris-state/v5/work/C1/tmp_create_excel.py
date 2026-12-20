import json, math, openpyxl, os

# compute results
B_bot = 20.0
L_bot = 12.0
D = 4.0
slope_h = 1.5
B_top = B_bot + 2 * slope_h * D
L_top = L_bot + 2 * slope_h * D
A_bot = B_bot * L_bot
A_top = B_top * L_top
V_bank = D/3.0 * (A_bot + A_top + math.sqrt(A_bot * A_top))
V_loose = V_bank * 1.25
truck_trips = math.ceil(V_loose / 12.0)

# create workbook
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Results"
ws["A1"] = "V_bank_m3"
ws["B1"] = round(V_bank,2)
ws["A2"] = "V_loose_m3"
ws["B2"] = round(V_loose,2)
ws["A3"] = "truck_trips"
ws["B3"] = int(truck_trips)

out_path = os.path.join(os.getcwd(), "out", "C1", "excavation.xlsx")
wb.save(out_path)
print('done')
