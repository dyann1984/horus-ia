#!/usr/bin/env python3
import json, math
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
truck_capacity = 12.0
truck_trips = math.ceil(V_loose / truck_capacity)
result = {"V_bank_m3": round(V_bank,2), "V_loose_m3": round(V_loose,2), "truck_trips": int(truck_trips)}
print(json.dumps(result))
