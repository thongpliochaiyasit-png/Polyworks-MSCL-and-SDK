# ปลั๊กอิน "Mahr MarCom Gauge" สำหรับ PolyWorks|Inspector 2026

ปลั๊กอินนี้รับค่าจากเครื่องมือวัด Mahr (เช่น MarCal 16EWRi ผ่าน i-Stick / i-RF) เข้า PolyWorks|Inspector โดยใช้งานแบบเดียวกับปลั๊กอิน Mitutoyo U-Wave คือขึ้นในรายการ Plug-ins ของ Workspace Manager ติ๊ก "Load at startup" ได้ มีคำสั่ง MSCL สำหรับใช้ใน macro และมีหน้าต่าง Panel สำหรับส่งค่าเข้า Object ที่เลือกอยู่

> **สถานะ 0.4.0:** ปลั๊กอินแบบ registration-free COM ตามตัวอย่าง CSharpCommands ของ PolyWorks 2026 ติดตั้งและขึ้นในรายการ Plug-ins แล้ว (ทดสอบ 9 ธ.ค. 2026) เวอร์ชันนี้เพิ่มการอ่านค่าจาก Text File และ Keyboard ของ MarCom ซึ่งไม่ต้องลงไดรเวอร์ ผ่านชุดทดสอบ 48 ข้อ แต่ **ยังไม่ได้ทดสอบการรับค่าใน PolyWorks จริง** ดู "สิ่งที่ยังต้องยืนยัน" ท้ายเอกสาร

## ทำไมไม่เหมือน U-Wave ทุกอย่าง

U-Wave, MicroRidge และ Sylvac เป็นปลั๊กอินประเภท "Gauging device" ที่ InnovMetric เขียนเอง ซึ่ง PolyWorks SDK ไม่ได้เปิดให้บุคคลภายนอกสร้างประเภทนี้ (ใน SDK มีให้เฉพาะ Probe, Scanner, Rotary table และปลั๊กอินคำสั่ง) ปลั๊กอินนี้จึงเป็น **ปลั๊กอินคำสั่ง (IIMPlugin + IIMCommand)** ที่ใส่ค่าลง Control ด้วยคำสั่ง `MEASURE CONTROL MEASURED` ของ Inspector เอง ผลที่ได้ใน Report, SPC และ Tolerance เหมือนการกรอกค่าวัดด้วยมือ แต่ Mahr จะไม่ขึ้นในรายการ `GAUGE DEVICE` และหน้าต่าง Gauging ของ Play Inspection

## เส้นทางข้อมูล (ไม่ต้องลงไดรเวอร์)

```
MarCal 16EWRi --(ไร้สาย)--> i-Stick (USB) --> MarCom Professional
   --"Transfer to: Text File"--> Documents\MarComProf\dat\Device1.txt --> ปลั๊กอินเฝ้าไฟล์ --> Inspector
```

i-Stick เป็นอุปกรณ์ ANT ไม่ใช่ COM port ปลั๊กอินจึงอ่านจาก i-Stick ตรงไม่ได้ ต้องให้ MarCom เป็นตัวกลาง วิธีที่แนะนำคือให้ MarCom เขียนค่าลง **Text File** แล้วให้ปลั๊กอินเฝ้าไฟล์นั้น วิธีนี้ไม่ต้องติดตั้งไดรเวอร์ COM เสมือน (ซึ่งเครื่องที่เปิด Application Control ของ Windows 11 จะบล็อก)

แหล่งค่าที่เลือกได้ใน Panel (ช่อง Source):

| Source | ใช้เมื่อ | ต้องลงไดรเวอร์ |
|---|---|---|
| **TextFile** (ค่าเริ่มต้น) | MarCom → Transfer to: Text File | ไม่ต้อง |
| **Keyboard** | MarCom → Transfer to: Keyboard code (เช่นกด F2) แล้วคลิกช่อง "Keyboard input" ใน Panel ก่อน | ไม่ต้อง |
| Serial | MarCom → Virtual Interface Box ผ่านคู่ COM เสมือน หรือเครื่องวัดที่ต่อสาย RS232 | ต้องมี COM port |
| Simulated | ลองโดยไม่ต่อเครื่องวัด | ไม่ต้อง |

## 1. ตั้งค่า MarCom Professional (Text File)

1. เปิดหน้าตั้งค่าเครื่องวัด i-RF1 → แท็บ **Transfer to** → เลือก **Text File**
2. ในช่อง **File** ใช้ค่าเดิม `C:\Users\<ชื่อผู้ใช้>\Documents\MarComProf\dat\Device1.txt` หรือเลือกไฟล์อื่นก็ได้
3. แท็บ **Settings** → **Request via** ตั้งเป็น F2 (ตามเดิม) หรือ None ถ้าต้องการกดปุ่ม DATA ที่ caliper
4. กด OK และตรวจว่าไอคอนเครื่องวัดเป็นสีเขียว
5. กด DATA (หรือ F2) 2 ถึง 3 ครั้ง แล้วเปิดไฟล์ด้วย Notepad เพื่อดูว่าค่าถูกเขียนลงไฟล์

ปลั๊กอินอ่านไฟล์ได้ทั้งแบบที่ MarCom เขียนต่อท้ายทีละบรรทัดและแบบเขียนทับทั้งไฟล์ ถ้าแต่ละบรรทัดมีหลายช่อง (เช่น `1;09.12.2026;12:00:01;2.73;mm`) ปลั๊กอินจะเลือกช่องที่เป็นตัวเลขทศนิยมช่องสุดท้ายให้เอง และไม่นับวันที่ เวลา หรือเลขลำดับ ถ้าเลือกผิด ให้ใส่เลขช่องใน "Text column" (1 = ช่องแรก) ไฟล์ที่เป็น UTF-16 หรือ UTF-8 ก็อ่านได้

## 2. (ทางเลือก) Serial ผ่าน COM เสมือน

ใช้เฉพาะเครื่องที่ติดตั้งไดรเวอร์คู่ COM ได้ (เช่น VSP Eltima): สร้างคู่ COM11 ↔ COM12 แล้วตั้ง MarCom → Settings → Emulation of Interface Box → Active = COM11 และ Transfer to = Virtual Interface Box จากนั้นตั้ง Source = Serial, COM12, 9600 ใน Panel ตรวจข้อความที่ออกมาได้ด้วย `python mahr_serial_probe.py COM12`

## 3. ติดตั้งปลั๊กอิน

ตั้งแต่ PolyWorks 2026 IR5 ปลั๊กอิน .NET เป็นแบบ **registration-free COM** (ฝัง type library และ COM manifest ไว้ใน DLL) ปลั๊กอินนี้ build ด้วยไฟล์ `Build\RegFreePolyWorksPlugin.targets` ชุดเดียวกับตัวอย่าง CSharpCommands จึงติดตั้งได้ด้วยการคัดลอกไฟล์เดียว ไม่ต้องใช้ RegAsm

1. ดาวน์โหลด artifact `MahrGaugePlugin` จาก GitHub Actions (workflow "Mahr gauge plug-in") หรือ build เองบน Windows ที่มี Visual Studio:
   `msbuild mahr_plugin\src\MahrGauge.Plugin\MahrGauge.Plugin.csproj /restore /p:Configuration=Release`
2. ปิด PolyWorks แล้วคลิกขวา `install_plugin.bat` → **Run as administrator**
   (คัดลอก `MahrGaugePlugin.dll` ไปที่ `C:\Program Files\InnovMetric\PolyWorks MS 2026\plugins` และลบ `MahrGauge.Plugin.dll` ของเวอร์ชันก่อน 0.3.2 ออก)
3. เปิด Workspace Manager → Tools → Options → **Plug-ins** → เลือก "Mahr MarCom Gauge" ติ๊ก **Load at startup** แล้วกด OK
4. เปิด Inspector แล้วไปที่เมนู **Mahr Gauge → Mahr Gauge Panel...** (หรือรันคำสั่ง `MAHR PANEL`) ตั้ง Source = **TextFile** ตรวจช่อง Text file ว่าตรงกับไฟล์ใน MarCom (กด "..." เพื่อเลือกได้) แล้วกด **Save & reconnect** จากนั้นกด DATA ที่ caliper ค่าจะขึ้นตัวใหญ่ใน Panel

การตั้งค่าเก็บที่ `%APPDATA%\MahrGaugePlugin\settings.ini` และบันทึกการทำงานอยู่ที่ `%APPDATA%\MahrGaugePlugin\plugin.log`
ถ้าต้องการลองโดยไม่ต่อเครื่องวัด ให้ตั้ง Source = **Simulated** แล้วกด "Request value"

## 4. ใช้งาน

### Panel (ไม่ต้องเขียน macro)

- เลือก Object (เช่น Custom Measurement) ใน Tree View
- ใส่ชื่อ Control ในช่อง **Control name(s)** (ดูชื่อได้จากคอลัมน์ Control ของ Object นั้น)
- กด DATA ที่ caliper แล้วกด **Send last value to selection** หรือติ๊ก **Send each value to the selected objects** เพื่อให้ส่งค่าทุกครั้งที่กด DATA
- **Gauge mode (ค่าเริ่มต้น, v0.6.0):** เลือก object หลายตัวใน Tree View แล้วกด **Start Gauge on selection** (หรือเปิด Gauge เอง) ทุกครั้งที่กด DATA ปลั๊กอินจะเอาค่าจาก Text File ไปใส่ช่องค่า (เช่น Diameter) ในหน้าต่าง "Create Measured Component" แล้วกด Create ให้เอง PolyWorks จะสร้างค่า measured และไปที่ object ถัดไป ทั้งหมดนี้ใช้ Windows UI Automation จึงไม่ขึ้นกับตำแหน่ง mouse ถ้าหาช่องไม่เจอ กด **Log Gauge dialog** แล้วส่ง plugin.log มา
- **ล็อคเครื่องมือ (v0.7.0):** ถ้า Text File มี serial number ต่อท้ายค่า (เช่น `5.76<Tab>4294967295`) panel จะแสดง Gauge S/N เลือก object แล้วกด **Lock selected objects to this S/N** ปลั๊กอินจะเขียน S/N ลง custom property "Gauge S/N" ของ object (ดู/แก้ได้ใน Object Properties) ตอนวัด ถ้า S/N ของค่าที่เข้ามาไม่ตรงกับที่ล็อคไว้ ค่าจะไม่ถูกใช้ มีเสียงเตือนและแถบสีแดงใน panel ส่วน object ที่ไม่ได้ล็อค ใช้เครื่องไหนวัดก็ได้
- **วัดทีละ object:** ติ๊ก **Send each value to the selected objects** และ **One object per value** แล้วเลือก object หลายตัวใน Tree View (เช่น circle 4–8) กด DATA แต่ละครั้ง ค่าจะเข้า object ถัดไปตามลำดับ ช่อง **Objects in order** ใช้พิมพ์ชื่อ object เองได้ (คั่นด้วย `;`) ถ้าเว้นว่างจะใช้ object ที่เลือกอยู่ ปุ่ม Back / Skip / Restart ใช้ย้อน ข้าม หรือเริ่มใหม่
- ในมาโคร: `MAHR MEASURE SEQUENCE ( "Diameter", "", 60000 )` รอค่าทีละ object จนครบ (กด Esc เพื่อหยุด)

### คำสั่ง MSCL

| คำสั่ง | ทำอะไร |
|---|---|
| `MAHR CONNECT ( "On" \| "Off" \| "Toggle" )` | เชื่อม/ตัดการเชื่อมต่อ |
| `MAHR CONNECT GET ( state )` | คืน "On"/"Off" |
| `MAHR MEASURE ( value, timeout_ms )` | หยุด macro รอจนกด DATA แล้วคืนค่าในหน่วยของ Project (กด Esc เพื่อยกเลิก) |
| `MAHR MEASURE TRIGGER` | ส่ง Request string ไปขอค่า (ถ้าตั้งไว้) |
| `MAHR MEASURE VALUES GET ( value )` | ค่าล่าสุดที่ได้รับ |
| `MAHR MEASURE CONTROL ( "control", "object", timeout_ms )` | รอค่าแล้วใส่ลง Control ของ Object ทันที (object ว่าง = Object ที่เลือกอยู่ คั่นหลายชื่อด้วย `;`) |
| `MAHR PANEL` | เปิด Panel |

ตัวอย่าง (`mahr_measure_custom.pwmacro`):

```
version "7.0"
MAHR CONNECT ( "On" )
DECLARE v
MACRO GUIDING_INSTRUCTIONS ( "On", "Measure WIDTH", "Press DATA on the Mahr caliper" )
MAHR MEASURE ( v, 60000 )
MEASURE CONTROL MEASURED ( { "Numerical Value" }, $v, { "Width" } )
MAHR MEASURE CONTROL ( "Numerical Value", "Height", 60000 )
MACRO GUIDING_INSTRUCTIONS ( "Off" )
```

`"Numerical Value"` เป็นชื่อสมมติ ให้แทนด้วยชื่อ Control จริงใน Project (`MEASURE CONTROL NAME ALL GET ( names, "Width" )` แสดงรายชื่อ Control ของ Object ได้)

### หน่วย

ปลั๊กอินรับ scaling factor จาก PolyWorks (IIMUnitsUser: ค่าจาก mm ไปเป็นหน่วยของ Project) ค่าที่มีหน่วย `mm` หรือ `in` แปลงให้อัตโนมัติ ถ้าบรรทัดไม่มีหน่วย จะใช้ค่า "Units if none" ใน Panel (ค่าเริ่มต้น Millimeter)

## โครงสร้างซอร์ส

```
mahr_plugin/src/MahrGauge.Core/      ตัวอ่านค่า MarCom, แหล่งข้อมูล (Text file, Keyboard, Simulated), GaugeHub, คำสั่ง MSCL, settings.ini
mahr_plugin/src/MahrGauge.Plugin/    ปลั๊กอิน COM (.NET Framework 4.8 x64, รวมซอร์ส Core ไว้ใน DLL เดียว): IIMPlugin, IIMCommandEnum, IIMUnitsUser, คำสั่ง MAHR, Serial, Panel
  Build/                             RegFreePolyWorksPlugin.targets จากตัวอย่าง CSharpCommands (ฝัง TLB + manifest)
  Interop/PolyWorksInterfaces.cs     interface COM ที่คัดจาก IDL ใน PolyWorksSDKReferenceGuideCOM.chm
mahr_plugin/tests/                   ชุดทดสอบ (dotnet test)
mahr_plugin/install/                 install_plugin.bat / uninstall_plugin.bat
mahr_plugin/macros/                  ตัวอย่าง macro
tools/mahr_serial_probe.py           ดูข้อความที่ MarCom ส่งออกทาง COM
```

## สิ่งที่ยืนยันจากตัวอย่าง CSharpCommands (PolyWorks 2026)

- ติดตั้งด้วยการคัดลอก DLL ไปที่โฟลเดอร์ plugins แล้วเลือกใน Tools → Options → Plug-ins (ไม่ต้องลงทะเบียน)
- ลำดับคำสั่ง (`CmdGet`), พารามิเตอร์ (`ParamGet`) และอาร์กิวเมนต์ (`ArgGet`) เริ่มที่ 0 ส่วนค่าภายในอาร์กิวเมนต์เริ่มที่ 1
- เมนูของปลั๊กอินเป็นเมนูระดับบนของตัวเอง (`Mahr Gauge\Mahr Gauge Panel...`)
- ปลั๊กอินเป็น .NET Framework 4.8 x64

## สิ่งที่ยังต้องยืนยันบนเครื่องจริง

1. **รูปแบบไฟล์ Text File (ยืนยันแล้ว):** MarCom เขียนต่อท้ายบรรทัดละ 1 ค่า เช่น `9.92` ตามด้วย CR/LF ซึ่งตรงกับที่ปลั๊กอินรองรับ
2. **การรัน `MEASURE CONTROL MEASURED` จากในคำสั่งของปลั๊กอิน** และการรอค่าระหว่างที่หน้าจอ PolyWorks ยังตอบสนอง
3. ปลั๊กอินใช้ interface COM ที่ประกาศเองจาก IDL (IID เดียวกับ `Interop.IMPluginLib.dll` ของ PolyWorks) จึง build ได้โดยไม่ต้องมี PolyWorks ติดตั้งในเครื่อง build
