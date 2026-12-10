# รายงานผลทดสอบ (เวอร์ชัน 0.2.0, 8 ธ.ค. 2026)

## ก. ผลทดสอบกับ PolyWorks|Inspector จริง

| เวอร์ชัน PolyWorks | IR | กรณีทดสอบ | ผล |
|---|---|---|---|
| PolyWorks 2026 | IR6 (build 3498) | การเชื่อมต่อด้วย `tools/inspector_probe.py` (8 ธ.ค. 2026, Project "CNC CMM_Complex Part" ใน `Demo Data Set_Update_2026.pwk`) | **ผ่าน** ดูรายละเอียดด้านล่าง |
| PolyWorks 2026 | IR6 | probe กับ Project ทดสอบหลัก "IMPart" ใน `Auto Inspection.pwk` (8 ธ.ค. 2026) | **ผ่าน**: piece 1, control view 1–2, report 1 |
| PolyWorks 2026 | IR6 | อ่านค่า Control ใน "control view 1" ของ IMPart (probe 2026-12-08h) | **ผ่าน**: surf pt 1–4 (Surface Distance) อ่าน measured, deviation, UTL 0.5, LTL -0.5 และผล test ได้ ส่วน nominal คืน error "The control does not have a nominal value." ซึ่งเป็นปกติของ Surface Distance โปรแกรมจึงใช้ nominal = measured − deviation (= 0) และไม่นับเป็นค่าที่อ่านไม่ได้ |
| PolyWorks 2026 | IR6 | วัดงานครบรอบ รอบที่ 1 (9 ธ.ค. 2026, Piece `IMPart_20261209_055144`) | **ไม่ผ่าน**: New Piece สำเร็จ แต่สแกนถูกเพิ่มเป็น Data Object ใหม่ `IMPart.stl (2)` แทนการ replace `IMPart.stl` แก้แล้วให้เลือก Data Object ก่อนนำเข้าและตรวจจำนวน Data Object หลังนำเข้า รอทดสอบรอบถัดไป |
| PolyWorks 2026 | IR6 | งานครบรอบด้วย 0.5.x (10 ธ.ค. 2026, Piece `IMPart_20261210_211530`) | **ผ่านถึงขั้นวัด**: เปิด Workspace/Project อัตโนมัติ (FILE OPEN_WORKSPACE + MODULE POLYWORKS_INSPECTOR START USING_OBJECTS), New Piece, replace `IMPart.stl` (source = ไฟล์สแกนใหม่, 203,076 จุด), align `best-fit to ref 1`, PIECE PLAY_EXTRACTION **ล้มที่ขั้นบันทึก**: "Call was rejected by callee" (Inspector ยังไม่ว่าง) แก้ใน 0.5.3 ให้รอแล้วลองใหม่ |

ผล probe บน Inspector จริง (ใช้เฉพาะคำสั่ง GET)
- เชื่อม COM ผ่าน `InnovMetric.PolyWorks.WorkspaceManager.26` ได้ และ `RunningModulesGet` เห็น Project ที่เปิดอยู่
- สคริปต์คอมไพล์ผ่านเมื่อขึ้นต้นด้วย `version "7.0"` และใช้การขึ้นบรรทัดแบบ CRLF ส่วน `CommandExecute` คืนค่า "Command is successful"
- **ตัวแปรยังอ่านผ่าน COM ได้หลังสคริปต์จบ** (`DECLARE pwt_probe 42` อ่านได้ค่า 42) จึงใช้วิธีอ่านผลวัดตามที่ออกแบบไว้ได้
- `PIECE NAME ALL GET` คืน `piece 20230417T072015`, `MEASURE CONTROL_VIEW NAME ALL GET` คืน control view 1–5 (ยังไม่มี View ชื่อ `SPC`) และ `TREEVIEW FORMATTED_REPORT NAME ALL GET` คืน `report 1`

## ข. ผลทดสอบในโหมดจำลอง (ไม่ใช่ Inspector)

สภาพแวดล้อม: Linux, Python 3.13, PySide6 6.12.1, pytest ใช้ `SimulatedInspector` ที่ทำงานขั้นละ 0.08–0.4 วินาที **ยังไม่ได้รันบน Windows** ผลรวม **22/22 ผ่าน**

| กรณีตามข้อ 7 | การทดสอบ | ผล |
|---|---|---|
| ไฟล์สอง Project เข้ามาระหว่างงานแรกกำลังวัด | `test_two_projects_arrive_while_first_is_measuring`: วัดทีละงานตามลำดับ ไม่มีงานซ้อนกัน มี PDF ครบ 3 ไฟล์ และไฟล์ย้ายไป Success | ผ่าน |
| ชื่อแบบ `(1)` `(2)` | `test_matching_short_names_and_copy_numbers`, `test_full_name_wins_before_stripping`, `test_startup_order`, `test_piece_names_are_unique` | ผ่าน |
| นามสกุลไม่ตรง Template | `test_extension_mismatch_goes_to_issues_before_opening_project`: ไฟล์ไป Issues พร้อม `.reason.txt` โดยไม่มีคำสั่งไป Inspector เลย | ผ่าน |
| ชื่อ Model กำกวมหรือไม่พบ Project | `test_ambiguous_model_goes_to_issue`, `test_matching_*` | ผ่าน |
| ไฟล์ที่ยังเขียนอยู่ | `test_file_still_being_written_waits_and_keeps_order`: สถานะ "รอไฟล์เขียนเสร็จ" และไฟล์ถัดไปไม่แซงคิว | ผ่าน |
| หยุด Monitoring | `test_stop_monitoring_lets_current_finish_and_starts_nothing` | ผ่าน |
| Stop งานปัจจุบัน | `test_stop_current_job`: สถานะ "กำลังรอการยกเลิก" → หยุดที่จุดปลอดภัย บันทึกขั้นที่ค้าง และคิวที่เหลือยังอยู่ | ผ่าน |
| PDF ล้มเหลวหลังบันทึก Piece | `test_pdf_failure_after_save_then_retry_pdf_only`: ไฟล์ไป Issues แล้วลองใหม่เฉพาะ PDF โดย **ไม่สร้าง New Piece ซ้ำ** จากนั้นไฟล์ย้ายไป Success | ผ่าน |
| ผลวัด NG | `test_ng_result_is_success_and_in_spc`: ไฟล์ไป Success และเข้ากราฟ SPC | ผ่าน |
| เปิดโปรแกรมใหม่หลังขัดข้อง | `test_restart_recovery`: งานที่บันทึกแล้วทำต่อเฉพาะ PDF งานที่ยืนยันไม่ได้รอให้ผู้ใช้ตรวจ และงานในคิวทำต่อตามปกติ | ผ่าน |
| SPC เลื่อนจาก 1–10 เป็น 2–11 | `test_spc_window_shifts_only_after_save`: ระหว่างวัดชิ้นที่ 11 กราฟยังเป็น 1–10 หลังบันทึกเป็น 2–11 และชิ้นที่ 12 ที่ถูก Stop ไม่ทำให้กราฟเปลี่ยน | ผ่าน |
| Serial / รหัสที่ระบบออก | `test_serial_binding_and_generated_reference` | ผ่าน |
| ลำดับคำสั่ง COM/MSCL | `test_com_adapter.py`: ใช้ IIMCommandCenter ปลอมแทน Inspector ตรวจสคริปต์ที่ส่งในแต่ละขั้น การอ่านผล OK/NG จาก Inspector การแปลง error เป็นขั้นที่ล้มเหลว และการปฏิเสธรูปแบบไฟล์หรือค่าที่ไม่รองรับ | ผ่าน (**ไม่ใช่การทดสอบ Inspector**) |

| เปิด PolyWorks / Workspace / Project อัตโนมัติจากหน้าจอหลัก (0.6.0) | `test_ui_autoopen.py`: ใช้ `examples/config_IMPart.json` กับหน้าต่างหลักจริง (offscreen) วางไฟล์ `IMPart.stl` ใน Watch ขณะ PolyWorks "ปิดอยู่" → โปรแกรมเปิด .pwk, ส่ง `FILE OPEN_WORKSPACE`, `TREEVIEW POLYWORKS_INSPECTOR_PROJECT SELECT`, `MODULE POLYWORKS_INSPECTOR START USING_OBJECTS` (ไม่ใช้ ModuleStart) แล้วทำ New Piece → Replace → Extraction → Save → PDF → ไฟล์ไป Success | ผ่าน (**PolyWorks ปลอม ไม่ใช่การทดสอบ Inspector**) |

ทดสอบหน้าจอด้วยการรันจำลอง 14 ไฟล์ผ่าน UI แล้วบันทึกภาพไว้ใน `docs/screenshots/`

## ค. ข้อจำกัดที่ต้องทราบ

1. **Stop ระหว่างรัน MSL:** PolyWorks COM API ไม่มีเมธอดยกเลิกสคริปต์ที่กำลังรัน (ตามเอกสาร SDK) โปรแกรมจึงไม่ขัดจังหวะ Inspector กลางคำสั่ง จะรอให้ขั้นที่กำลังรันจบก่อน แล้วหยุดที่จุดปลอดภัยถัดไป ช่วงรอจึงอาจยาวเท่ากับเวลาของขั้นนั้น เช่น ขั้นวัด ถ้า Stop ถูกกดระหว่างขั้น "บันทึกผล" แล้วขั้นนั้นจบ ชิ้นงานนั้นถือว่าบันทึกแล้ว จะเข้ากราฟ SPC และเหลือเพียง PDF ให้ทำต่อ การยกเลิกกลางคำสั่งต้องรอคำตอบจาก InnovMetric ว่าทำได้หรือไม่
2. **เปอร์เซ็นต์ความคืบหน้า:** เป็นความคืบหน้าตามขั้นตอน ได้แก่ เปิด Project 33%, New Piece 44%, นำเข้า 55%, วัดเสร็จ 67%, บันทึก 83%, PDF 100% ไม่ใช่ความคืบหน้าจริงภายในคำสั่งของ Inspector และค่าจะคงไว้ที่ค่าล่าสุดเมื่อหยุดหรือเกิดข้อผิดพลาด
3. **หน้าต่าง SPC ของ Inspector:** ยังไม่ได้ทดสอบว่าเปิดค้างระหว่าง New Piece ได้หรือไม่ จึงทำแผง SPC แยกในโปรแกรมที่อ่านจากผลที่บันทึกแล้ว และแสดงชื่อ Project กับ Control บนกราฟเสมอ
4. การวัดพร้อมกันหลายงานล็อกไว้ที่ 1 งาน
5. ผลจำลองกับผลจริงเก็บแยกกันด้วย flag `simulated` ทั้งในตารางประวัติและกราฟ SPC
