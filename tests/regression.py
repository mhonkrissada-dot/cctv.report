"""Browser regression tests for index.html (CCTV Report).

Run:  python3 tests/regression.py            (all tests)
      python3 tests/regression.py wa due     (tests whose name contains a word)

Each test opens the app in a fresh browser context, so localStorage and
IndexedDB start empty. No network is needed: Google Fonts failing to load is
expected and ignored. A test fails on any assertion error or uncaught page error.
"""
import asyncio
import datetime as dt
import json
import pathlib
import sys
import traceback

from playwright.async_api import async_playwright

APP = (pathlib.Path(__file__).resolve().parent.parent / "index.html").as_uri()
TZ = "Asia/Bangkok"
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def at(iso):
    return dt.datetime.fromisoformat(iso + "+07:00")


async def open_app(browser, when=None, note=None, perms=False, size=(1440, 900)):
    ctx = await browser.new_context(
        viewport={"width": size[0], "height": size[1]},
        timezone_id=TZ,
        permissions=["clipboard-read", "clipboard-write"] if perms else [],
    )
    page = await ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if when:
        await page.clock.install(time=at(when))
    await page.goto(APP)
    await page.wait_for_timeout(400)
    if note is not None:
        await page.evaluate(
            "n=>localStorage.setItem('cctv-note2',n)", json.dumps(note, ensure_ascii=False)
        )
        await page.reload()
        await page.wait_for_timeout(400)
    return ctx, page


async def quick_add(page, text):
    """Add cases through the 'paste project + time + text' box."""
    await page.fill("#qpaste", text)
    await page.click("[data-act=qadd]")
    await page.wait_for_timeout(350)
    if await page.locator("#msgdlg [data-m=keep]").count():
        await page.click("#msgdlg [data-m=keep]")
        await page.wait_for_timeout(150)
    await page.keyboard.press("Escape")


async def open_project(page, name):
    await page.click("#m-edit")
    await page.locator(".rail button", has_text=name).first.click()
    await page.wait_for_timeout(250)


async def case_id(page, needle):
    ta = page.locator("textarea[data-f=text]", has_text=needle).first
    return (await ta.get_attribute("id"))[2:]


async def attach_photo(page, cid, name="image.png", color="#c00", age_ms=0):
    await page.evaluate(
        """([cid,name,color,age])=>{var cv=document.createElement('canvas');cv.width=64;cv.height=40;
        var g=cv.getContext('2d');g.fillStyle=color;g.fillRect(0,0,64,40);
        return new Promise(r=>cv.toBlob(r,'image/jpeg')).then(bl=>{
          var f=new File([bl],name,{type:'image/jpeg',lastModified:Date.now()-age});
          var dtf=new DataTransfer();dtf.items.add(f);
          var inp=document.querySelector('.case[data-c="'+cid+'"] input[type=file]');
          inp.files=dtf.files;inp.dispatchEvent(new Event('change',{bubbles:true}))})}""",
        [cid, name, color, age_ms],
    )
    await page.wait_for_timeout(700)


# ---------------------------------------------------------------- tests


@test
async def loads_without_errors(b):
    ctx, pg = await open_app(b)
    assert await pg.locator("#m-edit").count() == 1
    for tab in ["#m-rep", "#m-wa", "#m-fold", "#m-edit"]:
        await pg.click(tab)
        await pg.wait_for_timeout(200)
        dup = await pg.evaluate(
            "()=>{var m={},d=[];document.querySelectorAll('[id]').forEach(e=>{if(m[e.id])d.push(e.id);m[e.id]=1});return d}")
        assert not dup, (tab, "duplicate ids", dup)
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def quick_paste_creates_cases(b):
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว 1 ตัว\nTIJ เวลา 22.10น. พบรถขยะ")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "พบแมว")
    assert await pg.input_value("#t-" + cid) == "10:00"
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def text_time_links_to_time_field(b):
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 04.40น. ทดสอบลิงก์")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "ทดสอบลิงก์")
    ta = pg.locator("#x-" + cid)
    await ta.focus()
    await ta.fill("")
    await ta.type("♦️ เวลาO2.27น. พบเห็นช่างสระ", delay=3)
    assert await pg.input_value("#t-" + cid) == "02:27", "letter O must read as 0"
    await pg.evaluate("document.activeElement.blur()")
    await pg.wait_for_timeout(250)
    await pg.fill("#t-" + cid, "03:15")
    await pg.wait_for_timeout(250)
    assert "เวลา03.15น." in await pg.input_value("#x-" + cid)
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def case_stays_in_shift_it_was_typed_in(b):
    ctx, pg = await open_app(b)
    await pg.click("[data-shift=night]")
    await quick_add(pg, "ELDN เวลา 23.00น. ทดสอบกะดึก")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "ทดสอบกะดึก")
    await pg.fill("#t-" + cid, "10:00")
    await pg.dispatch_event("#t-" + cid, "change")
    await pg.wait_for_timeout(300)
    assert await pg.locator("#msgdlg").count() == 1, "out-of-shift time must ask"
    await pg.click("#msgdlg [data-m=keep]")
    await pg.wait_for_timeout(200)
    assert await pg.locator("#x-" + cid).count() == 1, "case left the night view"
    await pg.click("[data-shift=day]")
    await pg.wait_for_timeout(250)
    assert await pg.locator("#x-" + cid).count() == 0, "case must not appear in day view"
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def suggestions_from_note(b):
    note = [["TIJ", "23:55", "เวลา23.55น. พบจนท.รปภ.เดินตรวจพื้นที่รอบโครงการ", 0],
            ["ELDN", "23:57", "เวลา23.57น. พบแมว 1 ตัว อยู่ภายในโครงการ", 0]]
    ctx, pg = await open_app(b, note=note)
    await quick_add(pg, "TIJ เวลา 10.00น. ทดสอบคำแนะนำ")
    await open_project(pg, "TIJ")
    cid = await case_id(pg, "ทดสอบคำแนะนำ")
    ta = pg.locator("#x-" + cid)
    await ta.focus()
    await ta.fill("♦️ ")
    await ta.press("End")
    await pg.keyboard.type("พบ", delay=20)
    await pg.wait_for_timeout(200)
    items = await pg.eval_on_selector_all("#sugg [data-sg]", "e=>e.map(x=>x.textContent)")
    assert items and "เดินตรวจ" in items[0], items  # same project ranks first
    await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(250)
    v = await pg.input_value("#x-" + cid)
    assert v.startswith("♦️ เวลา10.00น. พบจนท"), v
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def frequent_phrase_chip_adds_case(b):
    note = [["ELDN", "1:00", "เวลา01.00น. พบแมว 1 ตัว อยู่ภายในโครงการ", 0]] * 3
    ctx, pg = await open_app(b, when="2026-12-09T22:35:00", note=note)
    await quick_add(pg, "ELDN เวลา 10.00น. เคสแรก")
    await open_project(pg, "ELDN")
    chips = await pg.eval_on_selector_all(".proj .phrb", "e=>e.map(x=>x.textContent)")
    assert any("พบแมว" in c for c in chips), chips
    n0 = await pg.locator(".proj textarea[data-f=text]").count()
    await pg.locator(".proj .phrb").first.click()
    await pg.wait_for_timeout(300)
    assert await pg.locator(".proj textarea[data-f=text]").count() == n0 + 1
    assert "เวลา22.35น. พบแมว" in await pg.locator(".proj textarea[data-f=text]").last.input_value()
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def duplicate_photo_warns(b):
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 10.00น. รูปหนึ่ง\nELDN เวลา 10.05น. รูปสอง")
    await open_project(pg, "ELDN")
    c1 = await case_id(pg, "รูปหนึ่ง")
    c2 = await case_id(pg, "รูปสอง")
    await attach_photo(pg, c1, color="#f00")
    assert await pg.locator("#msgdlg").count() == 0
    await attach_photo(pg, c2, color="#f00")
    assert await pg.locator("#msgdlg").count() == 1, "same picture must warn"
    await pg.click("#msgdlg [data-m=skip]")
    await pg.wait_for_timeout(400)
    await attach_photo(pg, c2, color="#00f")
    assert await pg.locator("#msgdlg").count() == 0, "different picture must not warn"
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def photo_time_from_file_name(b):
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 04.40น. เวลาจากชื่อไฟล์")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "เวลาจากชื่อไฟล์")
    await attach_photo(pg, cid, name="Cam1_20261203011454.jpg")
    assert await pg.input_value("#t-" + cid) == "01:14"
    assert "เวลา01.14น." in await pg.input_value("#x-" + cid)
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def whatsapp_skips_patrol_and_next_button(b):
    ctx, pg = await open_app(b, perms=True)
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว\nELDN เวลา 10.30น. พบจนท.รปภ.เดินตรวจพื้นที่รอบโครงการ\nTIJ เวลา 11.00น. พบรถขยะ")
    await pg.click("#m-wa")
    await pg.wait_for_timeout(300)
    texts = await pg.eval_on_selector_all(".wacard .watx", "e=>e.map(x=>x.textContent)")
    assert not any("เดินตรวจ" in t for t in texts), texts
    for _ in range(2):
        await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(350)
    assert (await pg.inner_text(".wacount")).startswith("ส่งแล้ว 2 /"), await pg.inner_text(".wacount")
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def counts_table_blanks_and_patrol(b):
    ctx, pg = await open_app(b, perms=True)
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว\nELDN เวลา 10.30น. พบจนท.ตรวจพื้นที่ภายในโครงการ\nELDN เวลา 11.00น. พบจนท.ตำรวจ ตรวจพื้นที่")
    await pg.locator("button", has_text="สรุปกะ").first.click()
    await pg.wait_for_timeout(350)
    assert await pg.locator("#msgdlg table.cnt").count() == 1
    cells = await pg.eval_on_selector_all("#msgdlg table.cnt tbody td", "e=>e.map(x=>x.textContent)")
    assert "-" not in cells, "dashes must be gone"
    await pg.click("#msgdlg [data-act=cnt-day]")
    await pg.wait_for_timeout(300)
    col = (await pg.evaluate("navigator.clipboard.readText()")).split("\n")
    assert len(col) == 29, len(col)
    assert col[5] == "2", col  # ELDN row: cat + police, patrol not counted
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def report_date_follows_clock(b):
    cases = [("2026-12-09T06:58:00", "2026-12-08"), ("2026-12-09T07:05:00", "2026-12-09"),
             ("2027-01-01T05:30:00", "2026-12-31"), ("2028-03-01T06:59:00", "2028-02-29")]
    for when, want in cases:
        ctx, pg = await open_app(b, when=when)
        assert await pg.input_value("#date") == want, (when, await pg.input_value("#date"))
        await ctx.close()
    ctx, pg = await open_app(b, when="2026-12-09T06:55:00")
    await pg.clock.run_for(10 * 60 * 1000)
    assert await pg.input_value("#date") == "2026-12-08", "open app keeps yesterday after 07:00"
    await pg.clock.run_for(120 * 60 * 1000)
    assert await pg.input_value("#date") == "2026-12-09", "open app moves on at 09:00"
    await ctx.close()


@test
async def deadline_bar_for_night_report(b):
    # night shift enters a case at 02:00, then a fresh page is opened at 07:10 (same storage)
    ctx, pg = await open_app(b, when="2026-12-10T02:00:00")
    await quick_add(pg, "ELDN เวลา 01.30น. พบแมว 1 ตัว")
    pg2 = await pg.context.new_page()
    pg2.errors = []
    pg2.on("pageerror", lambda e: pg2.errors.append(str(e)))
    await pg2.clock.install(time=at("2026-12-10T07:10:00"))
    await pg2.goto(APP)
    await pg2.wait_for_timeout(500)
    assert await pg2.locator("#duebar").is_visible()
    txt = await pg2.inner_text("#duebar")
    assert "เหลืออีก 20 นาที" in txt and "09/12/2569" in txt, txt
    await pg2.locator("#duebar .duep", has_text="ELDN").click()
    await pg2.wait_for_timeout(300)
    assert await pg2.input_value("#date") == "2026-12-09"
    assert not pg2.errors, pg2.errors
    await ctx.close()


@test
async def report_page_message(b):
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว 1 ตัว")
    await pg.click("#m-rep")
    await pg.wait_for_timeout(300)
    body = await pg.evaluate(
        "()=>document.getElementById('app').innerText+[...document.querySelectorAll('#app textarea')].map(t=>t.value).join('\\n')")
    assert "พบแมว 1 ตัว" in body, body[:400]
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def excel_blank_text_is_kept_per_project(b):
    """The empty-hour text typed in the Excel view is remembered for the project on later days."""
    ctx, pg = await open_app(b, when="2026-12-09T10:00:00")
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว 1 ตัว")
    await open_project(pg, "ELDN")
    await pg.locator(".proj [data-act=xlview]").first.click()
    await pg.wait_for_timeout(300)
    await pg.fill("#xlblank", "ปกติดี")
    await pg.dispatch_event("#xlblank", "change")
    await pg.wait_for_timeout(200)
    await pg.keyboard.press("Escape")
    await pg.fill("#date", "2026-12-10")
    await pg.dispatch_event("#date", "change")
    await pg.wait_for_timeout(300)
    await quick_add(pg, "ELDN เวลา 11.00น. พบรถขยะ")
    await open_project(pg, "ELDN")
    await pg.locator(".proj [data-act=xlview]").first.click()
    await pg.wait_for_timeout(300)
    assert await pg.input_value("#xlblank") == "ปกติดี", await pg.input_value("#xlblank")
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def note_pad_rows_persist(b):
    """Note pad: add a row, type into it, reload, the row is still there (note storage + paste parser)."""
    ctx, pg = await open_app(b)
    await pg.evaluate("sessionStorage.setItem('cctv-note-unlock','1')")  # skip the PIN screen
    await pg.reload()
    await pg.wait_for_timeout(300)
    await pg.click("#notebtn")
    await pg.wait_for_timeout(200)
    await pg.click("#nadd")
    await pg.wait_for_timeout(200)
    cell = pg.locator("#nbody tr").last.locator("[contenteditable], input, textarea").last
    await cell.click()
    await pg.keyboard.type("พบแมวในโน้ต", delay=5)
    await pg.keyboard.press("Tab")
    await pg.wait_for_timeout(600)
    rows = await pg.evaluate("JSON.parse(localStorage.getItem('cctv-note2')||'[]')")
    assert any("พบแมวในโน้ต" in (r[2] or "") for r in rows), rows
    await pg.reload()
    await pg.wait_for_timeout(300)
    rows = await pg.evaluate("JSON.parse(localStorage.getItem('cctv-note2')||'[]')")
    assert any("พบแมวในโน้ต" in (r[2] or "") for r in rows), rows
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def photos_survive_reload(b):
    """Photos are stored in IndexedDB and come back after a reload."""
    ctx, pg = await open_app(b)
    await quick_add(pg, "ELDN เวลา 10.00น. มีรูป")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "มีรูป")
    await attach_photo(pg, cid, name="snap.jpg")
    n_before = await pg.locator('.case[data-c="' + cid + '"] img').count()
    assert n_before >= 1
    await pg.reload()
    await pg.wait_for_timeout(600)
    await open_project(pg, "ELDN")
    assert await pg.locator('.case[data-c="' + cid + '"] img').count() == n_before
    assert not pg.errors, pg.errors
    await ctx.close()


SYNC_URL = "https://script.google.com/macros/s/TEST/exec"


def fake_sheet():
    """In-memory stand-in for the Apps Script web app: cases by id plus deleted ids."""
    db = {"cases": {}, "tombs": set()}

    async def handle(route):
        body = json.loads(route.request.post_data or "{}")
        a = body.get("action")
        if a == "upsertCases":
            for c in body.get("cases", []):
                db["cases"][c["id"]] = c
                db["tombs"].discard(c["id"])
            res = {"ok": True}
        elif a == "deleteCases":
            for i in body.get("ids", []):
                db["cases"].pop(i, None)
                db["tombs"].add(i)
            res = {"ok": True}
        elif a == "pullAll":
            day = body.get("date")
            res = {"ok": True, "photos": [], "tombs": sorted(db["tombs"]),
                   "cases": [c for c in db["cases"].values() if not day or c.get("date") == day]}
        else:
            res = {"ok": True}
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(res))

    return db, handle


async def sync_device(b, handle):
    ctx, pg = await open_app(b)
    await pg.route(SYNC_URL, handle)
    await pg.evaluate("sessionStorage.setItem('cctv-data-unlock','1')")
    await pg.click("#m-data")
    await pg.wait_for_timeout(200)
    await pg.fill("#sy-url", SYNC_URL)
    await pg.dispatch_event("#sy-url", "change")
    await pg.fill("#sy-key", "k")
    await pg.dispatch_event("#sy-key", "change")
    await pg.click("#m-edit")
    await pg.wait_for_timeout(300)
    return ctx, pg


async def press_sync(pg):
    await pg.click("#syncnow")
    await pg.wait_for_timeout(200)
    for _ in range(100):
        if not await pg.evaluate("document.getElementById('syncnow').classList.contains('spin')"):
            break
        await pg.wait_for_timeout(100)
    await pg.wait_for_timeout(200)


async def all_text(pg):
    return " ".join(await pg.eval_on_selector_all("textarea", "e=>e.map(x=>x.value)"))


@test
async def sync_between_two_devices(b):
    """A adds a case and syncs, B receives it; A deletes it and syncs, B loses it."""
    db, handle = fake_sheet()
    ca, A = await sync_device(b, handle)
    cb, B = await sync_device(b, handle)
    await quick_add(A, "ELDN เวลา 10.00น. ทดสอบซิงก์")
    await press_sync(A)
    assert any("ทดสอบซิงก์" in c.get("text", "") for c in db["cases"].values()), db["cases"]
    await press_sync(B)
    await B.click("#m-edit")
    await B.locator(".rail button", has_text="ELDN").first.click()
    await B.wait_for_timeout(250)
    assert "ทดสอบซิงก์" in await all_text(B), "B did not receive the case"
    await open_project(A, "ELDN")
    cid = await case_id(A, "ทดสอบซิงก์")
    delete = A.locator('.case[data-c="' + cid + '"] [data-act=delcase]')
    await delete.click()  # first press arms the button ("ยืนยันลบ")
    await A.wait_for_timeout(150)
    await delete.click()  # second press deletes
    await A.wait_for_timeout(300)
    await press_sync(A)
    assert cid in db["tombs"], "delete did not reach the sheet"
    await press_sync(B)
    await B.wait_for_timeout(300)
    assert "ทดสอบซิงก์" not in await all_text(B), "B still shows the deleted case"
    assert not A.errors and not B.errors, (A.errors, B.errors)
    await ca.close()
    await cb.close()


@test
async def storage_full_warns(b):
    """When the browser refuses to store the data, the user is told instead of losing edits silently."""
    ctx, pg = await open_app(b)
    await pg.evaluate("""()=>{var orig=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){
        if(k==='cctv-log-v1')throw new DOMException('full','QuotaExceededError');
        return orig.call(this,k,v)}}""")
    await quick_add(pg, "ELDN เวลา 10.00น. พื้นที่เต็ม")
    await pg.wait_for_timeout(600)
    assert "บันทึกข้อมูลในเครื่องไม่สำเร็จ" in await pg.inner_text("#toast")
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def new_case_follows_its_own_shift(b):
    """At 15:53 with the night view left open, a new case belongs to the day shift and stays visible."""
    ctx, pg = await open_app(b, when="2026-12-19T15:53:00")
    await quick_add(pg, "ELDN เวลา 08.00น. เคสเช้า")
    await open_project(pg, "ELDN")
    await pg.click("[data-shift=night]")
    await pg.wait_for_timeout(200)
    await pg.locator(".proj [data-act=addcase]").first.click()
    await pg.wait_for_timeout(300)
    assert await pg.get_attribute("[data-shift=day]", "aria-pressed") == "true", "view should move to day"
    last = pg.locator(".proj .case").last
    cid = await last.get_attribute("data-c")
    assert await pg.input_value("#t-" + cid) == "15:53"
    sh = await pg.evaluate("id=>{var r=JSON.parse(localStorage.getItem('cctv-log-v1'));var o=null;Object.values(r.reports).forEach(d=>d.projects.forEach(p=>p.cases.forEach(c=>{if(c.id===id)o=c})));return o&&o.sh||null}", cid)
    assert sh is None, sh
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def kept_case_can_be_moved_back(b):
    """A case kept in the night shift with a day time shows a badge; pressing it moves the case to the day shift."""
    ctx, pg = await open_app(b)
    await pg.click("[data-shift=night]")
    await quick_add(pg, "ELDN เวลา 23.00น. ย้ายกลับ")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "ย้ายกลับ")
    await pg.fill("#t-" + cid, "10:00")
    await pg.dispatch_event("#t-" + cid, "change")
    await pg.wait_for_timeout(200)
    await pg.click("#msgdlg [data-m=keep]")
    await pg.evaluate("document.activeElement&&document.activeElement.blur()")
    await pg.click("[data-shift=night]")  # re-draw the page
    await pg.wait_for_timeout(300)
    badge = pg.locator('.case[data-c="' + cid + '"] [data-act=unpin]')
    assert await badge.count() == 1, "badge missing"
    await badge.click()
    await pg.wait_for_timeout(300)
    assert await pg.get_attribute("[data-shift=day]", "aria-pressed") == "true"
    assert await pg.locator("#x-" + cid).count() == 1
    assert await pg.locator('.case[data-c="' + cid + '"] [data-act=unpin]').count() == 0
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def out_of_shift_time_asks_and_can_move(b):
    """Typing 10:00 in the night view asks; 'no' moves the case to the day shift."""
    ctx, pg = await open_app(b)
    await pg.click("[data-shift=night]")
    await quick_add(pg, "ELDN เวลา 23.00น. ถามกะ")
    await open_project(pg, "ELDN")
    cid = await case_id(pg, "ถามกะ")
    await pg.fill("#t-" + cid, "10:00")
    await pg.dispatch_event("#t-" + cid, "change")
    await pg.wait_for_timeout(300)
    body = await pg.inner_text("#msgdlg")
    assert "กะกลางวัน" in body and "กะกลางคืน" in body, body
    await pg.click("#msgdlg [data-m=move]")
    await pg.wait_for_timeout(300)
    assert await pg.get_attribute("[data-shift=day]", "aria-pressed") == "true"
    assert await pg.locator("#x-" + cid).count() == 1
    # same time again: no second question once answered 'keep'
    await pg.click("[data-shift=night]")
    await quick_add(pg, "ELDN เวลา 23.30น. ถามครั้งเดียว")
    await open_project(pg, "ELDN")
    c2 = await case_id(pg, "ถามครั้งเดียว")
    await pg.fill("#t-" + c2, "11:00")
    await pg.dispatch_event("#t-" + c2, "change")
    await pg.wait_for_timeout(300)
    await pg.click("#msgdlg [data-m=keep]")
    await pg.wait_for_timeout(200)
    await pg.dispatch_event("#x-" + c2, "change")
    await pg.wait_for_timeout(300)
    assert await pg.locator("#msgdlg").count() == 0, "must not ask twice for the same time"
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def night_only_project_day_case_goes_to_day(b):
    """LP-SH is a night-only project; a 15:53 case is shown and reported in the day shift, not the night."""
    ctx, pg = await open_app(b, when="2026-12-19T15:53:00")
    await quick_add(pg, "LP-SH เวลา 15.53น. พบเห็นแม่บ้าน ปฏิบัติงาน")
    await pg.click("[data-shift=day]")
    await pg.wait_for_timeout(200)
    await open_project(pg, "LP-SH")
    assert await pg.locator("textarea[data-f=text]", has_text="แม่บ้าน").count() == 1, "missing in day view"
    await pg.click("[data-shift=night]")
    await pg.wait_for_timeout(250)
    assert await pg.locator("textarea[data-f=text]", has_text="แม่บ้าน").count() == 0, "still in night view"
    assert not pg.errors, pg.errors
    await ctx.close()


@test
async def phone_width_has_no_horizontal_scroll(b):
    ctx, pg = await open_app(b, size=(390, 844))
    await quick_add(pg, "ELDN เวลา 10.00น. พบแมว 1 ตัว")
    for tab in ["#m-edit", "#m-rep", "#m-wa"]:
        await pg.click(tab)
        await pg.wait_for_timeout(200)
        w = await pg.evaluate("document.documentElement.scrollWidth")
        assert w <= 390, (tab, w)
    assert not pg.errors, pg.errors
    await ctx.close()


# ---------------------------------------------------------------- runner


async def main(filters):
    chosen = [t for t in TESTS if not filters or any(f in t.__name__ for f in filters)]
    failed = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for t in chosen:
            try:
                await t(browser)
                print("PASS", t.__name__)
            except Exception:
                failed += 1
                print("FAIL", t.__name__)
                traceback.print_exc(limit=2)
        await browser.close()
    print(f"\n{len(chosen) - failed}/{len(chosen)} passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if asyncio.run(main(sys.argv[1:])) else 0)
