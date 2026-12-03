"""生成一份样例维修手册 PDF，用于在没有真实手册时验证链路。

用法：
    python scripts/make_sample_pdf.py

产出的 PDF 是脚本拼的，内容可信但格式简单。真实项目请换成厂商公开手册，
本文件只用来确认「解析 -> 切分 -> 索引 -> 检索」这条路是通的。
"""

import sys
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402

FONT = "china-s"
MARGIN = 56
PAGE_W, PAGE_H = 595, 842


def new_page(doc, title: str):
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    if title:
        page.insert_textbox(
            fitz.Rect(MARGIN, 40, PAGE_W - MARGIN, 70),
            title,
            fontname=FONT,
            fontsize=9,
            color=(0.4, 0.4, 0.4),
        )
    return page


def write_block(page, text: str, top: float = 80) -> float:
    rect = fitz.Rect(MARGIN, top, PAGE_W - MARGIN, PAGE_H - 60)
    used = page.insert_textbox(rect, text, fontname=FONT, fontsize=10, lineheight=1.7)
    return PAGE_H - 60 - used if used >= 0 else PAGE_H - 60


def draw_table(page, rows: list[list[str]], top: float, widths: list[float], row_h: float = 24):
    left = MARGIN
    total = sum(widths)
    scale = (PAGE_W - 2 * MARGIN) / total
    xs = [left]
    for w in widths:
        xs.append(xs[-1] + w * scale)
    bottom = top + row_h * len(rows)

    for y in [top + i * row_h for i in range(len(rows) + 1)]:
        page.draw_line(fitz.Point(left, y), fitz.Point(xs[-1], y), color=(0, 0, 0), width=0.7)
    for x in xs:
        page.draw_line(fitz.Point(x, top), fitz.Point(x, bottom), color=(0, 0, 0), width=0.7)

    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            page.insert_textbox(
                fitz.Rect(xs[c] + 4, top + r * row_h + 5, xs[c + 1] - 4, top + (r + 1) * row_h - 2),
                cell,
                fontname=FONT,
                fontsize=9,
            )
    return bottom


def build(out_path: Path):
    doc = fitz.open()

    # 封面
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_textbox(
        fitz.Rect(MARGIN, 260, PAGE_W - MARGIN, 330),
        "SV660N 伺服驱动器\n维修手册",
        fontname=FONT,
        fontsize=26,
        align=1,
    )
    page.insert_textbox(
        fitz.Rect(MARGIN, 380, PAGE_W - MARGIN, 420),
        "文档编号 SV660N-MA-2024　版本 V1.2",
        fontname=FONT,
        fontsize=10,
        align=1,
        color=(0.3, 0.3, 0.3),
    )

    # 第 1 章
    page = new_page(doc, "SV660N 伺服驱动器维修手册")
    write_block(
        page,
        """1 概述

1.1 产品说明
SV660N 系列为交流伺服驱动器，适配 200W 至 7.5kW 伺服电机，支持位置、速度、
转矩三种控制模式。本手册面向现场维修人员，说明常见故障的判断与处置方法。

1.2 安全须知
维修前必须切断主电源，并等待母线电容放电完成，放电时间不少于 10 分钟。
带电操作可能导致电击，严禁在未确认母线电压降至 36V 以下时接触接线端子。

1.3 型号说明
型号命名规则：SV660N - 4R8 - A - F，其中 4R8 表示额定输出电流 4.8A，
A 表示标准型，F 表示内置制动单元。""",
    )

    # 第 4.3 节
    page = new_page(doc, "SV660N 伺服驱动器维修手册")
    write_block(
        page,
        """4.3 报警代码

驱动器检测到异常时会显示 AL 开头的报警代码，同时切断输出。
排除故障后按面板 SET 键复位，或通过参数 P4.00 执行报警复位。

4.3.7 AL.21 过载

AL.21 表示驱动器检测到输出电流超过额定值的 120%，且持续时间超过 3 秒。

可能原因：
1. 机械负载过大或传动机构卡滞，导致电机堵转。
2. 加减速时间设置过短，启动瞬间电流冲击过大。
3. 电机动力线 U、V、W 相序接错，导致反转或电流异常。
4. 编码器线缆接触不良，速度反馈异常引起电流环振荡。

处置步骤：
1. 断开使能信号，用手盘车检查机械部分是否卡滞。
2. 查看参数 P0.05 的过载保护阈值，确认未被误改。
3. 将加减速时间参数 P1.12 从 0.1 秒调整为 0.3 秒以上。
4. 用万用表测量动力线 U-V、V-W、W-U 之间电阻，三相应基本平衡。
5. 检查编码器线缆插头是否松动，屏蔽层是否可靠接地。
6. 若以上均正常仍反复报警，更换驱动器试运行。

注意：连续三次触发 AL.21 且复位无效时，禁止强制运行，必须停机检查机械部分。""",
    )

    page = new_page(doc, "SV660N 伺服驱动器维修手册")
    write_block(
        page,
        """4.3.8 AL.22 欠压

AL.22 表示直流母线电压低于 200V。

可能原因：
1. 输入电源缺相，三相电压不平衡。
2. 整流桥模块损坏，输出直流电压偏低。
3. 制动单元短路，母线能量被异常泄放。

处置步骤：
1. 测量三相输入电压，偏差应小于 5%。
2. 测量母线电压，正常应在 280V 至 340V 之间。
3. 断开制动电阻，观察母线电压是否恢复。

4.3.12 电机运行异响与温升异常

现象描述：电机运行时发出嗡嗡声或周期性摩擦声，外壳温度超过 75 摄氏度。

可能原因：
1. 轴承磨损或润滑脂干涸，常见于连续运行 8000 小时以上。
2. 定子绕组匝间短路，表现为三相电流不平衡。
3. 电机与负载同轴度偏差超过 0.05 毫米。

处置步骤：
1. 用钳形表测量三相电流，不平衡度超过 10% 判定为绕组故障。
2. 断电后手动旋转电机轴，感觉是否有卡涩或旷量。
3. 检查轴承游隙，超过 0.1 毫米需更换轴承。
4. 用百分表测量联轴器同轴度，超差时重新找正。""",
    )

    # 参数表页
    page = new_page(doc, "SV660N 伺服驱动器维修手册")
    page.insert_textbox(
        fitz.Rect(MARGIN, 80, PAGE_W - MARGIN, 120),
        "5.2 常用轴承参数",
        fontname=FONT,
        fontsize=12,
    )
    rows = [
        ["型号", "内径mm", "外径mm", "额定动载荷kN", "额定静载荷kN"],
        ["6205", "25", "52", "14.0", "7.8"],
        ["6206", "30", "62", "19.5", "11.2"],
        ["6305", "25", "62", "22.5", "11.6"],
        ["6306", "30", "72", "28.1", "16.0"],
    ]
    bottom = draw_table(page, rows, 130, [2, 2, 2, 3, 3])

    write_block(
        page,
        """5.3 关键参数说明

P0.05 过载保护阈值，默认 120%，取值范围 100% 至 300%。
P1.12 加速时间，默认 0.1 秒，机械惯量大时应适当延长。
P4.00 报警复位，写入 1 执行复位，复位后自动归零。

参数修改后需断电重启才能生效，修改前请记录原值。""",
        bottom + 20,
    )

    # 维护页
    page = new_page(doc, "SV660N 伺服驱动器维修手册")
    write_block(
        page,
        """6 维护保养

6.1 日常检查
每班次检查驱动器散热风扇是否运转，进风口滤网是否积尘。
环境温度应保持在 0 至 45 摄氏度，湿度低于 90% 且无凝露。

6.2 定期维护
每 6 个月清理一次散热器积尘，用干燥压缩空气从下往上吹。
每 12 个月检查一次主回路端子紧固力矩，标准值为 1.2 牛米。
每 24 个月更换一次散热风扇，或风扇累计运行超过 20000 小时。

6.3 备件清单
常用备件包括散热风扇、制动电阻、控制板。更换控制板后需要重新
导入参数，建议维护前用上位机软件备份参数文件。""",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    doc.close()
    print(f"[sample] 已生成 {out_path}")


if __name__ == "__main__":
    build(config.RAW / "sv660n.pdf")
