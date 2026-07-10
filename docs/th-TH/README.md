**ภาษา:** [한국어](../../README.md) | [English](../en-US/README.md) | [日本語](../ja-JP/README.md) | [简体中文](../zh-CN/README.md) | ไทย

# channel-faqtory

ปลั๊กอินสำหรับ Claude Code / Codex ที่สร้างไฟล์ Excel สำหรับอัปโหลด FAQ แบบกลุ่มของ Channel Talk โดยอัตโนมัติ เพียงป้อน URL ของหน้า FAQ เพียงหน้าเดียว

## ภาพรวมความสามารถ

| สกิล | สิ่งที่สร้างขึ้น |
|---|---|
| `faqtory` | URL หน้า FAQ → ไฟล์ Excel สำหรับอัปโหลด FAQ แบบกลุ่มของ Channel Talk |
| `faqtory-audio` | ไฟล์ zip บันทึกเสียงการโทรของลูกค้า → ไฟล์ Excel สำหรับอัปโหลด FAQ แบบกลุ่มของ Channel Talk |
| `faqtory-docs` | รูปภาพ/PDF คู่มือการให้บริการ (โฟลเดอร์หรือ zip) → ไฟล์ Excel สำหรับอัปโหลด FAQ แบบกลุ่มของ Channel Talk |
| `channel-campaign` | คำขอภาษาธรรมชาติ → แผนแคมเปญการตลาดของ Channel Talk (Markdown) |
| `channel-workflow` | สถานการณ์ภาษาธรรมชาติ → แผนเวิร์กโฟลว์การให้บริการอัตโนมัติของ Channel Talk (Markdown) |
| `channel-develop` | ทำการติดตั้ง/เชื่อมต่อวิดเจ็ต Channel Talk แบบอัตโนมัติ + เขียนโค้ดเชื่อมต่อ Open API |

## การติดตั้ง

### ข้อกำหนดเบื้องต้น

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

สำหรับ `channel-develop` เท่านั้น:

```bash
node -v
```

ถ้าไม่มี ให้ติดตั้งตามระบบปฏิบัติการ:

| ระบบปฏิบัติการ | คำสั่งติดตั้ง |
|---|---|
| macOS (Homebrew) | `brew install node` |
| Windows (winget) | `winget install OpenJS.NodeJS.LTS` |
| Linux (Debian/Ubuntu, apt) | `sudo apt install nodejs npm` |
| อื่น ๆ | ดาวน์โหลดตัวติดตั้งจาก [nodejs.org](https://nodejs.org) |

### ติดตั้งจากมาร์เก็ตเพลส

**Claude Code**

```shell
/plugin marketplace add yujung7768903/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

อัปเดต:
```shell
claude plugin marketplace update
```

ถอนการติดตั้ง:
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```

**Codex**

```shell
codex plugin marketplace add https://github.com/yujung7768903/channel-faqtory --ref main
codex plugin add channel-faqtory@channel-faqtory
```

อัปเดต:
```shell
codex plugin marketplace upgrade channel-faqtory
```

ลบออก:
```shell
codex plugin remove channel-faqtory@channel-faqtory
```

> การ push คอมมิตใหม่ขึ้น GitHub main ไม่ได้ทำให้เครื่องของผู้ใช้อัปเดตอัตโนมัติ — มาร์เก็ตเพลสทำงานแบบ pull จึงต้องรันคำสั่งอัปเดตด้านบนเองเพื่อรับเวอร์ชันล่าสุด

### ดาวน์โหลดโค้ดมารันในเครื่องโดยตรง

```shell
git clone https://github.com/yujung7768903/channel-faqtory.git
cd channel-faqtory
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

```shell
# Claude Code
/plugin marketplace add /path/to/channel-faqtory
/plugin install channel-faqtory@channel-faqtory

# Codex
codex plugin marketplace add /path/to/channel-faqtory
codex plugin add channel-faqtory@channel-faqtory
```

หลังติดตั้งแล้วไม่ต้องตั้งค่าพาธเพิ่มเติม สามารถขอให้ทำงานได้ตามตัวอย่างด้านล่างทันที

## วิธีใช้งาน

### สร้างไฟล์ Excel ของ FAQ (`faqtory`)

หลังติดตั้งปลั๊กอินแล้ว เพียงป้อน URL ของหน้า FAQ หน้าเดียวก็สร้างไฟล์ Excel สำหรับอัปโหลด FAQ แบบกลุ่มของ Channel Talk ได้ Codex ใช้สกิล `src/skills/faqtory` เดียวกัน

| กรณี | ตัวอย่างคำขอ |
|---|---|
| คำสั่ง slash ของ Claude Code | `/faqtory <url>` |
| คำขอภาษาธรรมชาติ (Claude Code / Codex ใช้ร่วมกัน) | "สร้างไฟล์ Excel FAQ ของ Channel Talk จาก URL นี้: `<url>`" |

### ดึง FAQ จากไฟล์เสียงบันทึกการโทร (`faqtory-audio`)

สามารถสร้างไฟล์ Excel FAQ จากไฟล์ zip ที่รวมไฟล์เสียงบันทึกการโทรของฝ่ายบริการลูกค้าได้เช่นกัน การถอดเสียงทำงานในเครื่อง จึงไม่มีค่าใช้จ่ายหรือจำกัดจำนวนครั้งในการเรียก API

| กรณี | ตัวอย่างคำขอ |
|---|---|
| ค่าเริ่มต้น (ไม่ระบุเวลาเป้าหมาย — จะถามก่อนเริ่มประมวลผลหนึ่งครั้ง ค่าเริ่มต้น 30 นาที) | "สร้างไฟล์ Excel FAQ ของ Channel Talk จากไฟล์ zip นี้: `<พาธไฟล์ zip>`" |
| ระบุเวลาประมวลผลเป้าหมายล่วงหน้า (10/20/30 นาที) | "สร้างไฟล์ Excel FAQ จาก zip นี้ ให้เสร็จภายใน 10 นาที: `<พาธไฟล์ zip>`" |

การโทรที่เกินเวลาเป้าหมายจะถูกข้ามไปโดยไม่ประมวลผล หากต้องการประมวลผลทั้งหมด ให้ขอใหม่พร้อมกำหนดเวลาที่นานขึ้น เวลาประมวลผลจะแปรผันตามความยาวของการโทรและประสิทธิภาพของ CPU หากต้องการโมเดลที่แม่นยำกว่า สามารถกำหนดค่าเพิ่มเติมด้วย `--model-size medium` เป็นต้น

### ดึง FAQ จากเอกสารคู่มือ (`faqtory-docs`)

สามารถสร้างไฟล์ Excel FAQ จากรูปภาพหรือ PDF ของคู่มือการให้บริการที่ถ่ายหรือสแกนไว้ (พาธโฟลเดอร์หรือ zip) ได้เช่นกัน ไม่ใช้ OCR แต่จะอ่านรูปภาพ/PDF โดยตรงด้วยสายตาผ่านเครื่องมือ Read

| กรณี | ตัวอย่างคำขอ |
|---|---|
| คำขอพื้นฐาน | "สร้างไฟล์ Excel FAQ ของ Channel Talk จากโฟลเดอร์นี้: `<พาธโฟลเดอร์หรือ zip>`" |

ก่อนเริ่มดึงข้อมูล จะมีการถามหนึ่งครั้งว่าต้องการเก็บเนื้อหาที่อ่านไว้เป็นไฟล์ข้อความและบันทึกที่มาของเอกสารสำหรับแต่ละ FAQ หรือไม่ (ค่าเริ่มต้น: ไม่ต้อง ดำเนินการต่อเลย)

### สร้างแผนแคมเปญ (`channel-campaign`)

สร้างแผนแคมเปญการตลาดของ Channel Talk จากคำขอภาษาธรรมชาติเพียงประโยคเดียว สกิลนี้จะไม่สร้างหรือส่งแคมเปญจริง แต่จะสร้างเฉพาะเอกสารแผนงานในรูปแบบ Markdown (`output/campaign-plan/`) ที่นำไปวางในเครื่องมือแก้ไขของ Channel Talk ได้ทันที

| กรณี | ตัวอย่างคำขอ |
|---|---|
| แคมเปญกระตุ้นให้กลับมา | "สร้างแคมเปญกระตุ้นให้กลับมาสำหรับลูกค้าที่เข้าชม 3 ครั้งขึ้นไปใน 30 วันที่ผ่านมาแต่ยังไม่ซื้อ" |

เนื่องจากแคมเปญของ Channel Talk ไม่มีรูปแบบไฟล์นำเข้าจำนวนมากอย่างเป็นทางการเหมือน FAQ Excel สกิลนี้จึงทำได้แค่สร้างเอกสาร ส่วนการสร้าง/ส่งแคมเปญจริงต้องดำเนินการโดยผู้ใช้งานในเครื่องมือแก้ไขของ Channel Talk เอง

### สร้างแผนเวิร์กโฟลว์ (`channel-workflow`)

สร้างแผนเวิร์กโฟลว์ของ Channel Talk (การให้บริการอัตโนมัติ: ทริกเกอร์ · การกรอง · การทำงานทีละขั้นตอน · การแยกสาขา) จากคำอธิบายสถานการณ์ภาษาธรรมชาติเพียงประโยคเดียว ต่างจาก `channel-campaign` ที่ใช้เฉพาะแคมเปญการตลาดขาออก สกิลนี้ใช้เฉพาะสถานการณ์บอทให้บริการ/อัตโนมัติขาเข้าเท่านั้น จะไม่สร้างเวิร์กโฟลว์จริง แต่สร้างเฉพาะเอกสารแผนงานในรูปแบบ Markdown (`output/workflow-plan/`)

| กรณี | ตัวอย่างคำขอ |
|---|---|
| คำขอสถานการณ์พื้นฐาน | "จัดการนัดหมายตรวจรักษาและการให้คำปรึกษาของโรงพยาบาล" |
| ระบุ URL เว็บไซต์อ้างอิงด้วย | "ทำระบบอัตโนมัติให้คำปรึกษาของโรงพยาบาลสัตว์ XYZ โดยอ้างอิงจาก https://xyz-vet.com" |

ทริกเกอร์ทางโทรศัพท์ (IVR) และเวิร์กโฟลว์แบบโมดูลไม่อยู่ในขอบเขตการรองรับ

### ระบบอัตโนมัติสำหรับติดตั้ง Channel Talk & สนับสนุนการพัฒนา Open API (`channel-develop`)

ด้วย MCP server สำหรับการติดตั้งที่ Channel Talk จัดเตรียมไว้อย่างเป็นทางการ (`channel-talk-integration`) สกิลนี้จะจัดการติดตั้งวิดเจ็ต/เชื่อมต่ออีเวนต์/เชื่อมต่อข้อมูลสมาชิกให้ (A) หรือเขียนโค้ดเชื่อมต่อโดยใช้ Channel Talk Open API (`https://api.channel.io`, เอกสาร: [api-doc.channel.works](https://api-doc.channel.works)) ให้ (B) ต่างจากการสร้างไฟล์ Excel FAQ ตรงที่สกิลนี้จะแก้ไขโค้ดในโปรเจกต์โดยตรง

| กรณี | ตัวอย่างคำขอ |
|---|---|
| A. ติดตั้งวิดเจ็ต | "ติดตั้ง Channel Talk ให้หน่อย" |
| A. เชื่อมต่ออีเวนต์ | "เชื่อมต่ออีเวนต์ให้หน่อย" |
| A. เชื่อมต่อข้อมูลสมาชิก | "เชื่อมต่อข้อมูลสมาชิกให้หน่อย" |
| B. เขียนโค้ดเชื่อมต่อ Open API | "เขียนโค้ดดึงรายการยูสเซอร์แชท" |
| B. เขียนโค้ดเชื่อมต่อ Open API | "เขียนสคริปต์ลงทะเบียน webhook" |

MCP server ถูกรวมไว้ในไฟล์ `src/.mcp.json` ในรีโพซิทอรี (ภายในรากของปลั๊กอินคือ `.mcp.json`) จึงเริ่มทำงานอัตโนมัติเมื่อติดตั้ง/เปิดใช้งานปลั๊กอิน โดยต้องอนุมัติการเชื่อมต่อ MCP server เพียงครั้งเดียวในการใช้งานครั้งแรก โค้ดในกรณี B จะอ้างอิงสเปก OpenAPI ที่เกี่ยวข้อง รวมถึงการยืนยันตัวตน (`x-access-key`/`x-access-secret`) เฮดเดอร์เวอร์ชัน (`Channel-Version`) และข้อจำกัดอัตราการเรียกใช้ (rate limit)

## เรียนรู้เพิ่มเติม

รายละเอียดการทำงานภายใน (การครอว์ล การประมวลผลแบบขนานด้วยซับเอเจนต์ กฎการสร้างคำถาม) ขั้นตอนการเผยแพร่ขึ้นมาร์เก็ตเพลส และข้อจำกัดที่ทราบอยู่แล้ว ถูกรวบรวมไว้ที่ [`docs/DEVELOPMENT.md`](../DEVELOPMENT.md) (มีเฉพาะภาษาเกาหลี)
