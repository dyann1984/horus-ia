import docx, os, json, math
# compute same results
B_bot=20.0;L_bot=12.0;D=4.0;slope_h=1.5
B_top=B_bot+2*slope_h*D
L_top=L_bot+2*slope_h*D
A_bot=B_bot*L_bot
A_top=B_top*L_top
V_bank=D/3.0*(A_bot+A_top+math.sqrt(A_bot*A_top))
V_loose=V_bank*1.25
truck_trips=math.ceil(V_loose/12.0)

doc=docx.Document()
doc.add_heading('Excavation volume – C1', level=1)
doc.add_paragraph('Methodology: Bank volume obtained with the prismoidal formula, swell factor 25%, truck capacity 12 m³ per trip, whole trips required.')
doc.add_heading('Results', level=2)
doc.add_paragraph(f'Bank volume, V_bank = {V_bank:.2f} m³')
doc.add_paragraph(f'Loose volume, V_loose = {V_loose:.2f} m³')
doc.add_paragraph(f'Required truck trips, N_trucks = {truck_trips} trips')
out_path=os.path.join(os.getcwd(),'out','C1','report.docx')
doc.save(out_path)
print('done')
