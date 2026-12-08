# การเชื่อม PolyWorks|Inspector จริง (เวอร์ชัน 0.2.0)

เวอร์ชันที่ใช้งานจริง: **PolyWorks 2026 IR6** (ผู้ใช้ยืนยัน 8 ธ.ค. 2026)

แหล่งอ้างอิงที่ใช้ทั้งหมดคือไฟล์ที่อยู่ใน `msl/` ของ repo นี้ ได้แก่ `PolyWorksSDKReferenceGuideCOM.chm` (มี Release Notes ถึง 2026 IR5) และ `iminspect_CmdDesc.htm` (Command Reference ของ Inspector มี 14,325 คำสั่ง) ทุกคำสั่งที่โปรแกรมส่งไปยัง Inspector มีอยู่ในเอกสารเหล่านี้

## เส้นทาง COM

```
Workspace Manager (COM class ที่ตั้งในหน้าตั้งค่า)
  └─ IIMWorkspaceManager2::ModuleGet(workspace.pwk, project)   ถ้า Project ยังไม่เปิด → ModuleStart(E_PW_MODULE_TYPE_IMINSPECT = 2, …)
       └─ QueryInterface → IIMInspect::ProjectGetCurrent → IIMInspectProject::CommandCenterCreate
            └─ IIMCommandCenter::ScriptExecuteFromBuffer(สคริปต์ MSCL)  → ReturnValueIsSuccess / ReturnValueGetAsString
               IIMCommandCenter::ScriptVariableGetNbValues / ScriptVariableGetValueAsString  (อ่านผลวัด)
```

**ผล probe บนเครื่องผู้ใช้ (8 ธ.ค. 2026):** เครื่องนี้ติดตั้ง PolyWorks 2025 และ 2026 ไว้ทั้งคู่ จึงต้องใช้ ProgID ที่ระบุเวอร์ชัน
| ProgID | CLSID |
|---|---|
| `InnovMetric.PolyWorks.WorkspaceManager.26` (ค่าเริ่มต้นของโปรแกรม) | `{217032AC-9F14-4091-98A9-3E2F0B5602E7}` |
| `InnovMetric.PolyWorks.WorkspaceManager.25` (ไม่ใช้) | `{741BB2BC-AD45-4AD1-B58E-6DC2F6887A96}` |
| `InnovMetric.PolyWorks.IMInspect.26` | `{B29F2698-3F4E-4660-BFC7-D0D681FA0DED}` |

ตอนนี้ ProgID ที่ไม่มีเลขเวอร์ชันชี้ไปที่ .26 อยู่ แต่ถ้าติดตั้งหรือซ่อมเวอร์ชันอื่นภายหลังอาจเปลี่ยนได้ จึงตั้งค่าแบบมีเลขเวอร์ชันไว้ ส่วน Python บนเครื่องเป็น 3.11 แบบ 64 บิต และใช้ comtypes ได้

IID และลำดับเมธอดของแต่ละ interface คัดมาจากไฟล์ IDL ในเอกสาร SDK (ดู `pwt_scan/core/polyworks_com.py`) เอกสาร **ไม่ได้ระบุ CLSID/ProgID ของ Workspace Manager** (อยู่ในไฟล์ `IMWorkspaceManager_i.c` ของ SDK หรือใน registry) จึงต้องกรอกเองในหน้าตั้งค่า โดยหาได้จาก `tools\inspector_probe.py`

## คำสั่ง MSCL ที่ใช้ในแต่ละขั้น

| ขั้น | ไฟล์ | คำสั่ง (ตาม Command Reference) |
|---|---|---|
| เปิด Project | COM + `01_prepare` | `ModuleGet`/`ModuleStart`, `MACRO END_ON_ERROR ( "On" )`, `PIECE NEW OPTIONS LAUNCH_PLAY_INSPECTION ( "No" )` |
| New Piece | `02_new_piece` | `PIECE NEW ( ชื่อ Piece, Piece Template )`, และ `PIECE PROPERTIES CUSTOMIZABLE ( {Piece}, {Property}, {Serial} )` เมื่อตั้งชื่อ Property ไว้ |
| นำเข้าสแกน (replace) | `03a_list_data`, `03_import_scan` | `TREEVIEW DATA NAME ALL GET` (ก่อน/หลัง), `TREEVIEW OBJECT SELECT NONE`, `TREEVIEW OBJECT SELECT ( { Data Object }, "On" )`, `FILE IMPORT_DATA POLYGONAL_MODEL ( "ไฟล์", "stl", "Data Object เดิม" )` อาร์กิวเมนต์ที่ 3 ทำให้ replace ข้อมูลเดิม ถ้าไม่ตั้งชื่อ Data Object จะใช้ Data Object ลำดับที่ 1 ถ้าไม่พบชื่อที่ตั้งไว้จะไม่นำเข้า และถ้าหลังนำเข้ามี Data Object เพิ่มขึ้น (เช่น `IMPart.stl (2)`) งานจะหยุดเป็นข้อผิดพลาด ไม่ใช้ `DATA REPLACE FROM_FILE BROWSE` เพราะเปิดหน้าต่างเลือกไฟล์ |
| วัด | `04_measure` | `PIECE PLAY_EXTRACTION AUTOMATIC ( "Off" )`, `ALIGN DATA_ALIGNMENT ACTIVE ( กลุ่ม, Alignment, "Off" )`, `MEASURE EXTRACT MEASURED ( { Feature/Point … } )`, `PIECE PLAY_EXTRACTION AUTOMATIC ( "On" )` (ไม่ใช้ `PIECE PLAY_INSPECTION` เพราะเปิดหน้าต่างเลือกไฟล์ `DATA REPLACE FROM_FILE BROWSE`) ถ้าไม่ตั้ง Measure objects จะใช้ทุก Feature และ Comparison Point จาก `04b` |
| บันทึก | `05_save` | `FILE SAVE_PROJECT` |
| อ่านผลวัด | `05b`, `05c` | `MEASURE CONTROL_VIEW CONTROL NAME ALL GET`, `MEASURE CONTROL MEASURED GET`, `… NOMINAL GET`, `… TOLERANCE_ZONE LIMITS GET`, `… TEST TOLERANCE_ZONE_RESULT GET` |
| PDF | `06_export_pdf` | `FILE EXPORT_FORMATTED_REPORT PDF ( ไฟล์, "Off", ชื่อ Formatted Report )` |

ถ้า Control View ไม่คืน Control เลย (พบกับ "control view 1" บน 2026 IR6 ขณะที่ Project อยู่ในโหมดแก้ไข piece template) โปรแกรมจะใช้ Control ของทุก Feature แทน ผ่าน `TREEVIEW FEATURE NAME ALL GET` และ `MEASURE CONTROL NAME ALL GET`

ผล OK/NG ใช้ค่าที่ Inspector ตัดสินเอง ("Beyond upper/lower tolerance limit" = NG) และเก็บเฉพาะ Control ที่อยู่ใน Control View ที่ตั้งไว้ (ค่าเริ่มต้นชื่อ `SPC`) ดังนั้น **ทุก Project ต้องมี Control View ที่รวม Control ที่ต้องการติดตาม** ถ้าต้องการให้ผล OK/NG ของชิ้นงานครอบคลุมทุก Control ก็ต้องใส่ทุก Control ไว้ใน View นี้

## สิ่งที่ยังไม่ได้ยืนยัน (ต้องทดสอบบนเครื่องจริง)

1. **ตัวแปรยังอ่านได้หลังสคริปต์จบหรือไม่:** เอกสารไม่ได้ระบุ scope ของตัวแปรหลัง `ScriptExecuteFromBuffer` ใช้ `inspector_probe.py` ตรวจได้ (ผลอยู่ในหัวข้อ `variable_kept_after_script`)
2. **บรรทัด VERSION (ยืนยันแล้ว):** macro ที่ Inspector 2026 IR6 (build 3498) บันทึกเองขึ้นต้นด้วย `version "7.0"` (ตัวพิมพ์เล็ก) แล้วตามด้วยคอมเมนต์ `#` เสมอ ทุกสคริปต์ที่โปรแกรมส่งจึงขึ้นต้นแบบนี้ สาเหตุที่ probe รอบแรกคอมไพล์ไม่ผ่านคือไม่มีบรรทัดนี้
3. **ไวยากรณ์ของ MSCL:** ใช้รูปแบบที่ปรากฏในเอกสาร ได้แก่ สตริงในเครื่องหมายคำพูด, array แบบ `{ "a", "b" }`, ตัวแปร out ใช้ชื่อตัวแปร และคอมเมนต์ `#` ถูกตัดออกก่อนส่ง เอกสารไม่ได้บอกวิธี escape เครื่องหมาย `"` จึงปฏิเสธค่าที่มี `"`
4. **TOLERANCE_ZONE LIMITS เป็นค่าเทียบ Nominal หรือค่าจริง:** กราฟ SPC คิดเป็นค่าเทียบ Nominal ส่วนผล OK/NG ไม่ได้รับผลกระทบเพราะใช้ผลจาก Inspector
5. **ลำดับ import → align → extract ผ่าน COM ทั้งงาน** ยังไม่ได้รันจริงครบทุกขั้น (คำสั่งแต่ละบรรทัดมาจาก Command History ของผู้ใช้) ตัวอย่างตั้งค่าสำหรับ IMPart อยู่ที่ `examples/config_IMPart.json`
6. **`PIECE NEW` ต้องใช้ Piece Template ชื่อตรงกับที่อยู่ใน Project**
7. **การ Stop:** COM API ไม่มีเมธอดสำหรับยกเลิกสคริปต์ที่กำลังรัน จึงหยุดได้ระหว่างสคริปต์ คือหลังจบแต่ละขั้น (`MACRO PROGRESS CANCEL_REQUESTED GET` ใช้ได้เฉพาะในตัวสคริปต์เอง)
8. **ความคืบหน้า:** COM API ไม่ส่งความคืบหน้าระหว่างที่สคริปต์รัน จึงยังใช้ความคืบหน้าตามขั้นตอน
9. **กู้คืนหลังขัดข้อง:** `PIECE NAME ALL GET` บอกได้ว่ามี Piece อยู่ แต่บอกไม่ได้ว่าบันทึกแล้วหรือไม่ งานที่ค้างระหว่าง New Piece ถึงบันทึก จึงยังให้ผู้ใช้ตรวจเอง
10. **SPC ใน Inspector:** มีคำสั่งกลุ่ม `MEASURE OBJECT_CONTROL_SPC …` และ `PIECE FILTER QUERY` แต่ยังไม่ได้ทดสอบว่าหน้าต่าง SPC เปิดค้างได้ระหว่าง New Piece

## ขั้นตอนทดสอบบนเครื่อง PolyWorks

1. `pip install -r requirements.txt` (มี `comtypes` สำหรับ Windows) ใช้ Python 64 บิต เพราะตั้งแต่ PolyWorks 2025 รองรับเฉพาะแอป 64 บิต (ตาม Release Notes)
2. เปิด Workspace และ Project ตัวอย่างใน Inspector
3. รัน `python tools\inspector_probe.py` เพื่อหา COM class ของ Workspace Manager
4. รัน `python tools\inspector_probe.py --class <ค่าที่พบ> --project "<ชื่อ Project>"` แล้วส่งไฟล์ `tools\inspector_probe_result.json` กลับมา
5. ตั้งค่าโหมด Inspector ในโปรแกรม แล้วทดสอบกับไฟล์สแกน 1 ไฟล์ จากนั้นเปิดดูผลในแท็บประวัติ
