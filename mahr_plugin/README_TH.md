# ปลั๊กอิน "Mahr MarCom Gauge" สำหรับ PolyWorks|Inspector 2026

ปลั๊กอินนี้รับค่าจากเครื่องมือวัด Mahr (เช่น MarCal 16EWRi ผ่าน i-Stick / i-RF) เข้า PolyWorks|Inspector โดยใช้งานแบบเดียวกับปลั๊กอิน Mitutoyo U-Wave คือขึ้นในรายการ Plug-ins ของ Workspace Manager ติ๊ก "Load at startup" ได้ มีคำสั่ง MSCL สำหรับใช้ใน macro และมีหน้าต่าง Panel สำหรับส่งค่าเข้า Object ที่เลือกอยู่

> **สถานะ 0.2.0:** สร้างเป็นปลั๊กอินแบบ registration-free COM ตามตัวอย่าง CSharpCommands ของ PolyWorks 2026 แล้ว คอมไพล์และผ่านชุดทดสอบส่วนอ่านค่า (33 ข้อ) แต่ **ยังไม่ได้ทดสอบใน PolyWorks จริง** ดู "สิ่งที่ยังต้องยืนยัน" ท้ายเอกสาร

## ทำไมไม่เหมือน U-Wave ทุกอย่าง

U-Wave, MicroRidge และ Sylvac เป็นปลั๊กอินประเภท "Gauging device" ที่ InnovMetric เขียนเอง ซึ่ง PolyWorks SDK ไม่ได้เปิดให้บุคคลภายนอกสร้างประเภทนี้ (ใน SDK มีให้เฉพาะ Probe, Scanner, Rotary table และปลั๊กอินคำสั่ง) ปลั๊กอินนี้จึงเป็น **ปลั๊กอินคำสั่ง (IIMPlugin + IIMCommand)** ที่ใส่ค่าลง Control ด้วยคำสั่ง `MEASURE CONTROL MEASURED` ของ Inspector เอง ผลที่ได้ใน Report, SPC และ Tolerance เหมือนการกรอกค่าวัดด้วยมือ แต่ Mahr จะไม่ขึ้นในรายการ `GAUGE DEVICE` และหน้าต่าง Gauging ของ Play Inspection

## เส้นทางข้อมูล

```
MarCal 16EWRi --(ไร้สาย)--> i-Stick (USB, ANT) --> MarCom Professional
   --"Virtual Interface Box"--> COM เสมือน (เช่น COM11)  ==คู่พอร์ต VSP Eltima==  COM12 --> ปลั๊กอิน --> Inspector
```

i-Stick เป็นอุปกรณ์ ANT ไม่ใช่ COM port ปลั๊กอินจึงอ่านจาก i-Stick ตรงๆ ไม่ได้ และต้องให้ MarCom เป็นตัวกลาง ส่วนอีกทางหนึ่งคือให้ MarCom เขียนลง **Text file** แล้วให้ปลั๊กอินอ่านไฟล์นั้น (Source = TextFile)

## 1. สร้างคู่ COM เสมือน (VSP Eltima)

1. ติดตั้ง `C:\Program Files (x86)\MarCom\Driver\VSP Eltima 9.0.exe` (ถ้ายังไม่ได้ติดตั้ง)
2. เปิด Virtual Serial Port Driver แล้วสร้างคู่พอร์ต เช่น **COM11 ↔ COM12**
   - MarCom ส่งออกที่ COM11
   - ปลั๊กอินอ่านที่ COM12

## 2. ตั้งค่า MarCom Professional

1. เมนู Einstellungen (Settings) → **Emulation of Interface Box / Schnittstellenbox-Emulation** → ติ๊ก **Active** แถวแรก แล้วเลือก **COM11**
2. เปิดหน้าตั้งค่าเครื่องวัด i-RF1 → แท็บ **Ziel (Transfer to)** → เลือก **Virtual Interface Box** และใส่หมายเลขพอร์ต (ช่อง) เช่น 1
3. แท็บ Einstellungen → **Anforderung über (Request via)** ตั้งเป็น **Keine (None)** เพื่อให้ส่งค่าเมื่อกดปุ่ม DATA ที่ caliper (หรือคง F2 ไว้ก็ได้ถ้าต้องการกด F2)
4. กด OK และตรวจว่าไอคอนเครื่องวัดเป็นสีเขียว

ตรวจว่าค่าออกมาจริงก่อนติดตั้งปลั๊กอิน:

```
pip install pyserial
python mahr_serial_probe.py --list
python mahr_serial_probe.py COM12
```

กด DATA ที่ caliper ทุกบรรทัดควรขึ้น `value=...` ถ้าขึ้น `NOT RECOGNISED` ให้ส่งไฟล์ `mahr_serial_probe.log` กลับมา เพราะรูปแบบข้อความของ Virtual Interface Box ไม่มีเอกสารเผยแพร่ ตัวอ่านค่าจึงเขียนให้รับได้หลายแบบ (`6.97`, `+0006.970 mm`, `01+0006.97`, `01: -6,97 mm`) และไม่รับข้อความ error

## 3. ติดตั้งปลั๊กอิน

ตั้งแต่ PolyWorks 2026 IR5 ปลั๊กอิน .NET เป็นแบบ **registration-free COM** (ฝัง type library และ COM manifest ไว้ใน DLL) ปลั๊กอินนี้ build ด้วยไฟล์ `Build\RegFreePolyWorksPlugin.targets` ชุดเดียวกับตัวอย่าง CSharpCommands จึงติดตั้งได้ด้วยการคัดลอกไฟล์เดียว ไม่ต้องใช้ RegAsm

1. ดาวน์โหลด artifact `MahrGaugePlugin` จาก GitHub Actions (workflow "Mahr gauge plug-in") หรือ build เองบน Windows ที่มี Visual Studio:
   `msbuild mahr_plugin\src\MahrGauge.Plugin\MahrGauge.Plugin.csproj /restore /p:Configuration=Release`
2. ปิด PolyWorks แล้วคลิกขวา `install_plugin.bat` → **Run as administrator**
   (คัดลอก `MahrGauge.Plugin.dll` ไปที่ `C:\Program Files\InnovMetric\PolyWorks MS 2026\plugins` และลบไฟล์ของเวอร์ชัน 0.1.0 ถ้ามี)
3. เปิด Workspace Manager → Tools → Options → **Plug-ins** → เลือก "Mahr MarCom Gauge" ติ๊ก **Load at startup** แล้วกด OK
4. เปิด Inspector แล้วไปที่เมนู **Mahr Gauge → Mahr Gauge Panel...** (หรือรันคำสั่ง `MAHR PANEL`) ตั้ง Source = Serial, COM port = COM12, Baud 9600 แล้วกด **Save & reconnect**

การตั้งค่าเก็บที่ `%APPDATA%\MahrGaugePlugin\settings.ini` และบันทึกการทำงานอยู่ที่ `%APPDATA%\MahrGaugePlugin\plugin.log`
ถ้าต้องการลองโดยไม่ต่อเครื่องวัด ให้ตั้ง Source = **Simulated** แล้วกด "Request value"

## 4. ใช้งาน

### Panel (ไม่ต้องเขียน macro)

- เลือก Object (เช่น Custom Measurement) ใน Tree View
- ใส่ชื่อ Control ในช่อง **Control name(s)** (ดูชื่อได้จากคอลัมน์ Control ของ Object นั้น)
- กด DATA ที่ caliper แล้วกด **Send last value to selection** หรือติ๊ก **Send each value to the selected objects** เพื่อให้ส่งค่าทุกครั้งที่กด DATA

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
mahr_plugin/src/MahrGauge.Core/      ตัวอ่านค่า MarCom, แหล่งข้อมูล (Text file, Simulated), GaugeHub, คำสั่ง MSCL, settings.ini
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

1. **รูปแบบข้อความของ Virtual Interface Box:** ยืนยันด้วย `mahr_serial_probe.py`
2. **การรัน `MEASURE CONTROL MEASURED` จากในคำสั่งของปลั๊กอิน** และการรอค่าระหว่างที่หน้าจอ PolyWorks ยังตอบสนอง
3. ปลั๊กอินใช้ interface COM ที่ประกาศเองจาก IDL (IID เดียวกับ `Interop.IMPluginLib.dll` ของ PolyWorks) จึง build ได้โดยไม่ต้องมี PolyWorks ติดตั้งในเครื่อง build
