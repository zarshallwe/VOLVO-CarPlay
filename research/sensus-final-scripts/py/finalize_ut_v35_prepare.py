from pathlib import Path
import json
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_UT_V35_from_V32'
p=W/'src/session.h';s=p.read_text(encoding='utf-8')
s=s.replace('cruise/navigation content. Do not chase suggestUI with map_link, URL switches or camera zoom.','cruise/navigation content. Do not chase phone suggestions with URL switches or camera zoom.')
s=s.replace('    // automatic day/night. Cards are independently finished to black/white by dim_edge.h on the car side.\n','    // automatic day/night. Native cards remain exactly as the phone draws them.\n')
p.write_text(s,encoding='utf-8')
assert 'maneuverLayout' not in s and 'map_link' not in s and 'mapSuggestAt' not in s
assert 'map?110u:175u' in s and 'map?83u:200u' in s and 'status->main>0' in s
assert 'dim_edge' not in (W/'src/dim.h').read_text()
result={'source':str(W),'base':'UQ/V32','tag':'UT','version':35,'main_canvas':[896,1024],'main_physical_mm':[175,200],'cluster_canvas':[768,576],'cluster_output':[640,480],'native_cluster_url':'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no','native_pixels_untouched':True,'first_main_frame_gate':True}
(R/'ut_v35_from_v32_prepare.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
