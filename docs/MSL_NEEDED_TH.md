# สิ่งที่ยังต้องขอ (อัปเดต 8 ธ.ค. 2026)

ได้รับแล้ว: เอกสาร PolyWorks SDK COM/C++ (มี Release Notes ถึง 2026 IR5) และ Command Reference ของ Inspector ทำให้ใส่คำสั่ง MSCL จริงและเส้นทาง COM ได้ครบทั้ง 6 ขั้น (ดู [INSPECTOR_COM_TH.md](INSPECTOR_COM_TH.md))

ยังต้องขอ:

1. ~~เวอร์ชัน PolyWorks และ IR~~ ได้รับแล้ว: **PolyWorks 2026 IR6** ส่วนเอกสาร SDK ที่ได้รับมี Release Notes ถึง 2026 IR5 ถ้ามีเอกสารของ IR6 ให้ส่งมาเพื่อเทียบอีกครั้ง
2. **ผลจาก `tools\inspector_probe.py` ขั้นที่ 2** (ขั้นแรกได้ CLSID ของ Workspace Manager `{741BB2BC-AD45-4AD1-B58E-6DC2F6887A96}` แล้ว): ให้เปิด Project ใน Inspector แล้วรัน `python tools\inspector_probe.py --class {741BB2BC-AD45-4AD1-B58E-6DC2F6887A96} --project "<ชื่อ Project>"` แล้วส่งไฟล์ json กลับมา ที่รันบนเครื่อง PolyWorks (`inspector_probe_result.json`) ใช้ยืนยัน COM class ของ Workspace Manager และยืนยันว่าตัวแปร MSCL ยังอ่านได้หลังสคริปต์จบ
3. **Project ตัวอย่าง 2 ชุด** พร้อมข้อมูลต่อไปนี้
   - ไฟล์ Workspace (.pwk) และชื่อ Project
   - ชื่อ Piece Template
   - ชื่อ Formatted Report ที่จะส่งออก PDF
   - Control View สำหรับ SPC (ถ้ายังไม่มี ให้สร้างชื่อ `SPC`)
   - ไฟล์สแกนตัวอย่าง 1 ไฟล์ที่ผล OK และ 1 ไฟล์ที่ผล NG
4. **Command History** ของการทำ New Piece → นำเข้า → Play Inspection → Save → ส่งออก PDF ด้วยมือ 1 รอบ ใช้เทียบไวยากรณ์และอาร์กิวเมนต์กับสคริปต์ใน `msl/` เช่น นำเข้าเป็น Polygonal Model หรือแทนที่ Data Object เดิมใน Template
5. **ชื่อ Customizable Piece Property** ที่ใช้เก็บ Serial Number (ถ้ามี)
6. **ไลเซนส์:** ใช้ Inspector พร้อมกันได้กี่ตัว ต้องรู้ก่อนเปิดการวัดหลาย Project พร้อมกัน
7. (ถ้ามี) โฟลเดอร์ `goodies\PolyWorksSDK\samples\Python` จากเครื่องที่ติดตั้ง PolyWorks ซึ่งเป็นตัวอย่าง Python อย่างเป็นทางการที่เรียก MSCL ใน Inspector ที่เปิดอยู่ ใช้เทียบวิธีเชื่อมต่อ
