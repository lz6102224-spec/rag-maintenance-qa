# 阶段 1 · 数据准备 —— 手册采集清单

采集口径：仅取厂商官网公开发布的 PDF，无需注册、无登录墙。
采集时间：2026-12-03

## 一、已入库手册（7 份 / 2228 页）

| doc_id | 类别 | 品牌·型号 | 文档名称 | 页数 | 大小 | 语言 | 中文页 | 「故障」出现次数 |
|---|---|---|---|---|---|---|---|---|
| `g120.pdf` | 变频器 | 西门子 SINAMICS G120（CU230P-2） | 控制单元 CU230P-2 参数手册 2020/09 | 848 | 4.8 MB | 中文 | 846 | 1473（报警 658 / 诊断 140） |
| `acs580.pdf` | 变频器 | ABB ACS580 | 标准控制程序 固件手册 | 614 | 12.8 MB | 中文 | 612 | 792（诊断 152） |
| `v90.pdf` | 伺服驱动器 | 西门子 SINAMICS V90 PTI + SIMOTICS S-1FL6 | 操作说明 2017/04 | 418 | 22.5 MB | 中文 | 418 | 304（报警 148 / 诊断 42） |
| `cr.pdf` | 离心泵 | 格兰富 GRUNDFOS CR / CRI / CRN | 安装和使用说明书 | 72 | 9.2 MB | 中文 | 27 | 11 |
| `upa.pdf` | 潜水泵 | KSB UPA / UPA S | 安装维护手册 | 88 | 9.0 MB | 中文 | 86 | 24 |
| `etanorm_rsy.pdf` | 导热油泵/热水泵 | KSB Etanorm-RSY | 安装维护手册 | 64 | 3.9 MB | 中文 | 62 | 20 |
| `ts20c.pdf` | 螺杆空压机 | 寿力 Sullair TS20C | Users Manual（02250184-783 R00） | 124 | 3.0 MB | **英文** | 0 | 5（Troubleshoot） |

合计 **2228 页**。类别覆盖：变频器 2 / 伺服 1 / 泵 3 / 空压机 1。

## 二、官方直链（可复现）

| doc_id | 官方来源 |
|---|---|
| `g120.pdf` | `https://cache.industry.siemens.com/dl/files/303/109782303/att_1033826/v1/G120_CU230P-2_List_Manual_0920_zh_CHS.pdf` |
| `v90.pdf` | `https://cache.industry.siemens.com/dl/files/469/109748469/att_923793/v1/V90_PTI_1FL6_op_instr_0417_zh-CHS.pdf` |
| `acs580.pdf` | `https://search.abb.com/library/Download.aspx?DocumentID=3AXD50000016430&LanguageCode=zh&DocumentPartId=&Action=Launch`（文档号 3AXD50000016430，跳转后落到 `cn.library.e.abb.com/public/.../3AXD50000016430_ZH_ACS580_FW_H_A5.pdf`，链接带时效签名，需现取现下） |
| `cr.pdf` | `https://api.grundfos.com/literature/Grundfosliterature-6119733.pdf` |
| `upa.pdf` | KSB 文档服务：`documentNumber=3400.86`、`documentType=YTO`、`documentPart=ZH`、`salesOrg=1000` |
| `etanorm_rsy.pdf` | KSB 文档服务：`documentNumber=1223.8`、`documentType=YTO`、`documentPart=ZH`、`salesOrg=5101` |
| `ts20c.pdf` | `https://www.sullair.com/sites/default/files/support/products/manuals/02250184-783(r00).pdf` |

KSB 的下载入口形如：
`https://live-commerce-proxy-e2e-sales.ksb.com/rest/v2/ksb/users/anonymous/odata/disfile?application=PDF&documentType=YTO&documentNumber=<编号>&documentPart=ZH&documentVersion=<版本>&salesOrg=<销售组织>&extension=PDF&mimetype=application/pdf`
（`checksum` 必须与文档版本匹配，缺失即 404）

## 三、与原始要求的差异（需知悉）

1. **页数**：已按确认口径接受完整手册。实测完整版伺服/变频手册普遍 400~850 页，`g120.pdf` 848 页、`acs580.pdf` 614 页、`v90.pdf` 418 页，三本即占 1880 页，是总量 2228 页的主因。若后续要压成本，建议从这三本里按章节切出「报警/故障诊断」子集做解析对象。
2. **空压机仅 1 本且为英文**：阿特拉斯·科普柯官网只发布英文/中文**样本**（leaflet），中文《使用说明书》在 `servaid.atlascopco.com` 登录墙后；寿力官网 `sullair.com` 的 manuals 目录只有英文版，中文版（如 88290006-536）仅见于第三方转载站，不符合"官网公开"口径。
3. **伺服仅 1 本**：汇川 SV660N 与台达 ASDA-B3 官网下载中心均为前端 SPA，PDF 直链由登录态/前端脚本动态拼装，无法在无浏览器环境直连；台达文件服务器路径亦做了隐藏。已改由西门子 V90 替代。
4. **`cr.pdf` 中文段是 CID 字体**：`pypdf` 抽取会得到乱码（`ᇏ໓ $/`），**必须用 PyMuPDF（fitz）** 才能正确抽出「中文 (CN) 安装和使用说明书」。这一点对后续解析脚本选型有直接影响——建议统一用 PyMuPDF 而非 pypdf。
5. **`ts20c.pdf` 是 AES 加密 PDF**：读取需 `cryptography` 包，`pypdf` 会报 `cryptography>=3.1 is required`。

## 四、校验方式

```bash
python -c "
import fitz,glob
for f in sorted(glob.glob('data/raw/*.pdf')):
    d=fitz.open(f); print(f, len(d), 'pages')
"
```
