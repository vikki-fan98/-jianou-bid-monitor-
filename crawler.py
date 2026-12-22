# -*- coding: utf-8 -*-
"""
建瓯招投标信息抓取器
数据源：
  [已接入·稳定] 中国政府采购网  ccgp.gov.cn        —— 政府采购类（含福建政采网同步公告）
  [已接入·稳定] 全国公共资源交易平台 ggzy.gov.cn   —— 工程类招投标 + 政府采购
  [已接入·稳定] 南平市公共资源交易平台(建瓯板块) ggzy.np.gov.cn/jo/ —— 建瓯本地公告（工程/政采/企业自主）
  [已接入·稳定] 福建省政府采购网 zfcg.czt.fujian.gov.cn —— 政采意向/采购公告/结果公告（RSA+MD5加密已逆向）
  [已接入·稳定] 工采通电子招投标交易平台 easy-prt.com —— 工程类招投标（SM4 ECB全链路加密已逆向）
  [已接入·稳定] 南平市行政服务中心 xzfw.np.gov.cn —— 建瓯项目审批办件公示（含立项审批/初步设计审批等）
  [已接入·稳定] 建瓯市人民政府网 jo.gov.cn —— 建瓯本地公示公告（含项目审批/批复/立项等，反爬cookie绕过）
  [已接入·稳定] 建瓯市人民政府网(项目批准) jo.gov.cn —— 项目批准服务和结果信息栏目（规划许可证批后公示等）
  [已接入·稳定] 福建省投资项目在线审批监管平台 120.35.29.78 —— 建瓯项目申报动态（备案/审批/核准类项目代码与进度）
  [已接入·稳定] 建瓯市立医院 joslyy.com —— 医院采购公告（市场调研/采购公告/成交公告/结果公告等）
关键词：建瓯（标题/采购人/代理/摘要/地区命中即收录）
范围：默认抓取近 30 天为底库，前端默认展示近 7 天（可切换）
重点商机标记：抓取公告正文（工采通源已支持），检测“允许分支机构以
  分公司名义参与投标”类资格条款（银行、保险、石油石化、电力、电信等
  行业），命中即打 branch_bid=1 —— 电信分公司可直接投标，一律归入信息化，
  前端以醒目橙色徽标“允许分公司投标”提示
输出：data.js（供 index.html 加载）、data.json
"""
import requests, re, json, time, hashlib, base64, urllib.parse, os
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
from gmssl.sm4 import CryptSM4, SM4_ENCRYPT, SM4_DECRYPT
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 输出目录始终为脚本所在目录，避免因工作目录不同写错位置
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
KEYWORD = "建瓯"
EXTRA_KEYWORDS = ["南平市特殊教育学校"]  # 补充关键词：名称不含"建瓯"但实际在建瓯的单位
ALL_KEYWORDS = [KEYWORD] + EXTRA_KEYWORDS

# 信息化项目识别 —— 两级特征词匹配：
#   第一级（标题）：全量词表，标题语义明确、误判率低
#   第二级（摘要/公告类型）：仅强特征词，且先剔除政采公告样板文案——
#     摘要常混入"为便于供应商及时了解政府采购信息""福建省政府采购网上公开信息系统"
#     等通用前言/操作指引，弱词（信息/系统/平台等）在摘要层极易误判
INFO_KEYWORDS = [
    "信息化", "数字化", "智能化", "智慧", "大数据", "云计算", "云平台", "政务云",
    "数字乡村", "数字经济", "数智", "算力", "人工智能", "AI",
    "系统", "平台", "软件", "数据库", "网站", "网页", "小程序", "公众号", "APP",
    "网络", "5G", "物联网", "互联网", "通信", "光纤", "光缆", "专线", "城域网",
    "监控", "安防", "雪亮", "天网", "门禁", "一卡通", "闸机", "道闸",
    "人脸", "车牌", "报警联网", "联网报警",
    "视频会议", "录播", "音视频", "LED", "显示屏", "电子屏", "大屏",
    "机房", "综合布线", "弱电", "UPS", "服务器", "路由器", "交换机", "存储",
    "防火墙", "等保", "等级保护", "网络安全", "密评", "态势感知",
    "指挥调度", "应急指挥",
    "OA", "办公自动化", "电子政务", "一网通办", "一网统管", "网上办事",
    "电子证照", "电子监察", "电子病历", "电子招投标",
    "GIS", "地理信息", "北斗", "定位", "传感器", "在线监测", "自动监测",
    "监测", "测报", "采购意向",
    "自动控制", "运维", "集成", "自助", "扫码", "收银", "排队叫号",
    "终端", "数据", "档案数字化", "数字档案",
]

# 摘要层专用强特征词（措辞更完整，不会出现在样板文案中）
INFO_KEYWORDS_SUMMARY = [
    "信息化", "数字化", "智能化", "智慧", "大数据", "云计算", "云平台", "政务云",
    "数字乡村", "数智", "算力", "人工智能",
    "软件开发", "网站建设", "小程序", "公众号",
    "物联网", "5G", "雪亮工程", "视频监控", "监控设备", "安防", "门禁", "一卡通",
    "闸机", "人脸识别", "视频会议", "录播", "LED屏", "LED显示", "显示屏", "电子屏", "大屏",
    "机房建设", "综合布线", "弱电", "UPS", "服务器", "路由器", "交换机", "防火墙",
    "等保", "等级保护", "网络安全", "态势感知",
    "OA", "办公自动化", "电子政务", "一网通办", "一网统管", "电子证照", "电子病历",
    "GIS", "地理信息", "北斗", "传感器", "在线监测", "自动监测", "测报",
    "指挥调度", "应急指挥", "运维服务", "系统集成", "报警联网",
]

# 摘要样板文案（政采公告通用前言/操作指引，与项目内容无关，匹配前剔除）
_SUMMARY_BOILER = [
    re.compile(r'为便于供应商及时了解政府采购信息.*?(?:公开如下|如下)[:：]?'),
    re.compile(r'福建省政府采购网[^，。；;,;]*?信息系统'),
    re.compile(r'免费申请账号[^，。；;,;]*?获取采购文件'),
]

# “允许分支机构（分公司）以分公司名义参与投标”资格条款检测 ——
# 条款措辞各平台/各代理机构不统一，实测至少两种写法：
#   ① ……本次招标要求投标人须具备独立法人资格(银行、保险、石油石化、电力、电信等有行业
#      特殊情况的，取得营业执照的分支机构可以分公司名义参与投标……须提供总公司……授权函)……
#   ② 本项目允许银行、保险、石油、石化、电力、电信等行业以分公司的名义参与投标响应，
#      但必须提供有效的授权书，否则按无效响应处理。
# 因此不做固定句式匹配，改为“分句级要素共现”判断：同一分句内同时出现
#   [分公司/分支机构] + [投标/响应/参加/参与] + [允许/可以/可/接受/名义]
# 即命中；仅当分句含明确的排除性表述（不接受分公司/分支机构投标）时不命中。
# 命中意义：电信、银行、保险、石油石化、电力等行业分公司（如电信建瓯分公司）
# 可直接参与投标，属重点商机线索 → branch_bid=1，并强制归入信息化
_BRANCH_ORG = re.compile(r'分公司|分支机构')
_BRANCH_ACT = re.compile(r'投标|响应|参加|参与')
_BRANCH_PERMIT = re.compile(r'允许|可以|可|接受|名义')
_BRANCH_EXCLUDE = re.compile(r'(不接受|不接收|拒绝|禁止|不允许).{0,10}(分公司|分支机构)')

def detect_branch_bid(text):
    """检测公告正文/摘要是否含"允许分支机构（分公司）以分公司名义参与投标"类资格条款
    返回1/0。按分句做要素共现判断，兼容不同措辞（是否提"分支机构""授权函/授权书"
    "行业特殊情况"均可）；明确排除性条款（不接受分公司投标）不命中"""
    if not text:
        return 0
    t = re.sub(r'<[^>]+>', ' ', text)  # 公告正文为富文本，先去HTML标签
    if not _BRANCH_ORG.search(t):
        return 0
    for sent in re.split(r'[。；;\n\r]', t):
        if not _BRANCH_ORG.search(sent):
            continue
        if not _BRANCH_ACT.search(sent):
            continue
        if not _BRANCH_PERMIT.search(sent):
            continue
        if _BRANCH_EXCLUDE.search(sent):
            continue
        return 1
    return 0


def classify_info(item):
    """识别是否信息化项目，返回1/0
    规则优先级：
      0) 允许分支机构（分公司）参与投标条款（branch_bid）——
         电信分公司可直投的重点商机，一律归入信息化
      1) 采购意向公开 —— 属商机线索，一律归入信息化
      2) 标题命中全量特征词 —— 信息化
      3) 摘要（剔除政采样板文案后）命中强特征词 —— 信息化
      4) 其余 —— 非信息化
    """
    if item.get("branch_bid"):
        return 1
    nt = (item.get("notice_type") or "") + " " + (item.get("title") or "")
    if "采购意向" in nt or "意向公开" in nt:
        return 1
    t1 = (item.get("title") or "").lower()
    for kw in INFO_KEYWORDS:
        if kw.lower() in t1:
            return 1
    s = " ".join(x for x in [item.get("summary") or "", item.get("notice_type") or ""] if x)
    for pat in _SUMMARY_BOILER:
        s = pat.sub('', s)
    t2 = s.lower()
    for kw in INFO_KEYWORDS_SUMMARY:
        if kw.lower() in t2:
            return 1
    return 0

# 省级行政区（用于 ccgp 地区提取）
PROVINCES = ["北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
             "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
             "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
             "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆", "大连",
             "宁波", "厦门", "青岛", "深圳", "新疆兵团"]
CCGP_TYPES = ["公开招标公告", "竞争性磋商公告", "竞争性谈判公告", "资格预审公告",
             "单一来源公告", "询价公告", "邀请公告", "中标公告", "成交公告",
             "更正公告", "终止公告", "废标公告", "合同公告", "招标公告", "其他公告"]


def _extract_budget_from_text(text):
    """从文本中正则提取金额，返回格式化字符串（如 '19.6万元'）
    支持格式: 预算金额：196000元 / 预算(元)：196,000.00 / 预算金额：19.6万元
             / 控制价 / 最高限价 / 项目预算 / 中标（成交）金额：229764元 / 成交金额：28.6000（万元）
    """
    if not text:
        return ""
    # 模式列表: (正则, 数字组号, 单位组号)；单位组可为 None（无单位则按元处理）
    # 注意: 单位必须是"捕获组"，否则 m.group(2) 越界
    patterns = [
        (r'预算(?:金额)?[（(]?(?:元|人民币)?[)）]?[：:\s]*([\d,]+\.?\d*)\s*(（万元）|万元|万|元)', 1, 2),
        (r'控制价[：:\s]*([\d,]+\.?\d*)\s*(（万元）|万元|万|元)', 1, 2),
        (r'最高限价[：:\s]*([\d,]+\.?\d*)\s*(（万元）|万元|万|元)', 1, 2),
        (r'项目(?:总)?预算[：:\s]*([\d,]+\.?\d*)\s*(（万元）|万元|万|元)', 1, 2),
        (r'(?:中标|成交|中标（成交）)金额[：:\s]*([\d,]+\.?\d*)\s*(（万元）|万元|万|元)', 1, 2),
        (r'(?:中标|成交|中标（成交）)金额[：:\s]*([\d,]+\.?\d*)', 1, None),
        (r'(?:标的)?金额\s*（元）[：:\s]*([\d,]+\.?\d*)\s*(元)', 1, 2),
    ]
    for pat, num_g, unit_g in patterns:
        m = re.search(pat, text)
        if m:
            num_str = m.group(num_g).replace(',', '')
            try:
                num = float(num_str)
            except ValueError:
                continue
            if unit_g and m.group(unit_g) in ("万元", "万", "（万元）"):
                num *= 10000
            return _format_amount(num)
    return ""


def _format_amount(num):
    """将数值格式为中文金额字符串"""
    if num <= 0:
        return ""
    if num >= 10000:
        wan = num / 10000
        if wan == int(wan):
            return f"{int(wan)}万元"
        return f"{wan:.2f}万元".rstrip('0').rstrip('.')
    return f"{int(num) if num == int(num) else num}元"


def _format_fjzfcg_budget(budget_str):
    """福建省政府采购网 budget 字段（纯数字字符串，单位元）"""
    if not budget_str:
        return ""
    try:
        num = float(budget_str.replace(',', ''))
        return _format_amount(num)
    except (ValueError, TypeError):
        return ""


def _format_gct_budget(budget_str):
    """工采通 budget 字段（如 '1235059元'）"""
    if not budget_str:
        return ""
    # 提取数字部分
    m = re.search(r'([\d,]+\.?\d*)\s*(元|万元|万)?', str(budget_str))
    if not m:
        return ""
    num_str = m.group(1).replace(',', '')
    unit = m.group(2) or ""
    try:
        num = float(num_str)
        if unit in ("万元", "万"):
            num *= 10000
        return _format_amount(num)
    except (ValueError, TypeError):
        return ""


def norm_title(t):
    """归一化标题用于跨源去重：去【】地区前缀、空格、标点"""
    if not t:
        return ""
    t = re.sub(r'[\s\u3000]+', '', t)
    t = re.sub(r'^【[^】]*】', '', t)
    t = re.sub(r'[（(【\[].*?[)）】\]]', '', t)
    t = re.sub(r'[，,。.、；;：:！!？?\-_—–/\\]', '', t)
    return t


# ============================================================
# 数据源1：中国政府采购网  ccgp.gov.cn  (默认近7天)
# ============================================================
def fetch_ccgp(keyword=KEYWORD, max_pages=6):
    items = []
    seen_urls = set()
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "http://www.ccgp.gov.cn/",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    })
    base = "http://search.ccgp.gov.cn/bxsearch"
    # 两种搜索方式合并：关键词命中 + 采购人命中（覆盖标题不含"建瓯"的政采项目）
    searches = [
        {"kw": keyword, "buyerName": "", "tag": "kw"},
        {"kw": "", "buyerName": keyword, "tag": "buyer"},
    ]
    for srch in searches:
        for page in range(1, max_pages + 1):
            params = {"searchtype": "1", "page_index": str(page), "bidSort": "",
                      "buyerName": srch["buyerName"], "projectId": "", "pinMu": "", "bidType": "",
                      "dbselect": "bidx", "kw": srch["kw"],
                      "radiodate": "", "district": "", "state": "", "pdate": ""}
            try:
                r = s.get(base, params=params, timeout=25)
                r.encoding = r.apparent_encoding or "utf-8"
            except Exception as e:
                print(f"  [ccgp/{srch['tag']}] 第{page}页请求失败: {e}")
                break
            html = r.text
            if page == 1:
                m = re.search(r'共找到\s*(\d+)\s*条', html)
                print(f"  [ccgp/{srch['tag']}] 共找到 {m.group(1) if m else '?'} 条（默认近7天）")
            soup = BeautifulSoup(html, "lxml")
            page_cnt = 0
            for li in soup.find_all("li"):
                a = li.find("a", href=re.compile(r'ccgp\.gov\.cn/.*?t\d{8}_\d+\.htm'))
                if not a:
                    continue
                title = a.get_text(strip=True)
                link = a["href"]
                if not link.startswith("http"):
                    link = "http://www.ccgp.gov.cn" + link
                text = re.sub(r'\s+', ' ', li.get_text(" ", strip=True)).strip()
                tm = re.search(r'(\d{4}\.\d{2}\.\d{2}\s+\d{2}:\d{2}:\d{2})', text)
                publish_time = tm.group(1).replace(".", "-") if tm else ""
                m2 = re.search(r'采购人[：:]\s*([^|]+?)\s*\|', text)
                purchaser = m2.group(1).strip() if m2 else ""
                agency = ""
                m3 = re.search(r'代理机构[：:]\s*([^|]+?)\s*\|', text)
                if m3:
                    agency = re.sub(r'\s*(公开|邀请|竞争性磋商|竞争性谈判|单一来源|资格预审|询价|中标|成交|更正|终止|废标|合同|其他|招标)*\s*公告\s*$', '', m3.group(1)).strip()
                # 公告类型（正则匹配常见类型词）
                notice_type = ""
                for tp in CCGP_TYPES:
                    if tp in text:
                        notice_type = tp
                        break
                # 地区
                region = ""
                for prov in PROVINCES:
                    if re.search(r'\|\s*' + prov + r'\b', text):
                        region = prov
                        break
                # 摘要：标题后 到 时间戳前 的正文
                summary = ""
                if tm and title:
                    i = text.find(title)
                    j = text.find(tm.group(1))
                    if i >= 0 and j > i:
                        summary = text[i + len(title):j].strip(" |")
                if link in seen_urls:
                    continue
                seen_urls.add(link)
                items.append({
                    "source": "中国政府采购网", "source_code": "ccgp",
                    "business_type": "政府采购",
                    "title": title, "url": link, "publish_time": publish_time,
                    "purchaser": purchaser, "agency": agency, "platform": "",
                    "notice_type": notice_type, "region": region or "福建",
                    "summary": summary,
                    "budget": _extract_budget_from_text(summary),
                })
                page_cnt += 1
            print(f"  [ccgp/{srch['tag']}] 第{page}页新增 {page_cnt} 条")
            if page > 1 and page_cnt == 0:
                break
            time.sleep(0.8)
    return items


# ============================================================
# 数据源2：全国公共资源交易平台  ggzy.gov.cn  (工程01 + 政采02，可配置天数)
# ============================================================
def fetch_ggzy(keyword=KEYWORD, days=30, max_pages=5):
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": "https://www.ggzy.gov.cn/deal/dealList.html",
        "Origin": "https://www.ggzy.gov.cn",
    })
    url = "https://www.ggzy.gov.cn/information/pubTradingInfo/getTradList"
    today = datetime.now().strftime("%Y-%m-%d")
    begin = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    biz_map = {"01": "工程建设", "02": "政府采购"}
    for deal_classify, biz in biz_map.items():
        for page in range(1, max_pages + 1):
            form = {
                "DEAL_CLASSIFY": deal_classify, "DEAL_TIME": "06",
                "TIMEBEGIN": begin, "TIMEEND": today,
                "FINDTXT": keyword, "PAGENUMBER": str(page), "PAGESIZE": "20",
            }
            try:
                r = s.post(url, data=form, timeout=25)
                data = r.json()
            except Exception as e:
                print(f"  [ggzy] {biz} 第{page}页失败: {e}")
                break
            d = data.get("data") or {}
            if page == 1:
                print(f"  [ggzy] {biz} 近{days}天共 {d.get('total','?')} 条")
            records = d.get("records") or []
            for rec in records:
                link = rec.get("url", "")
                if link and not link.startswith("http"):
                    link = "https://www.ggzy.gov.cn" + link
                pt = rec.get("publishTime", "")
                if pt and len(pt) == 10:
                    pt = pt + " 00:00:00"
                items.append({
                    "source": "全国公共资源交易平台", "source_code": "ggzy",
                    "business_type": biz,
                    "title": rec.get("title", "").strip(),
                    "url": link, "publish_time": pt,
                    "purchaser": "", "agency": "",
                    "platform": rec.get("transactionSourcesPlatformText", ""),
                    "notice_type": rec.get("informationTypeText", ""),
                    "region": rec.get("provinceText", ""),
                    "summary": " ".join(x for x in [
                        rec.get("businessTypeText", ""),
                        rec.get("industryTypeText", ""),
                        rec.get("informationTypeText", ""),
                    ] if x),
                    "budget": "",
                })
            pages = d.get("pages", 1) or 1
            if page >= pages or not records:
                break
            time.sleep(0.6)
    return items


# ============================================================
# 数据源3：南平市公共资源交易平台(建瓯板块)  ggzy.np.gov.cn/jo/
#   接口: POST .../frontAppAction.action?cmd=getPageInfoList
#   天然建瓯专属（siteGuid 固定），含工程/政采/企业自主等本地公告
#   无服务端时间筛选，客户端按 infodate 过滤；每页20条，无 total
# ============================================================
NP_JO_SITE = "786f0f85-5221-4610-832c-aa832f106e90"  # 建瓯站点固定 siteGuid
NP_JO_BASE = "https://ggzy.np.gov.cn"
# 栏目配置: (categoryNum, 业务类型, 公告类型)
NP_CATEGORIES = [
    ("010001", "工程建设", "招标公告"),
    ("010002", "工程建设", "补充通知"),
    ("010003", "工程建设", "招标答疑纪要"),
    ("010004", "工程建设", "中标候选人公示"),
    ("010005", "工程建设", "中标结果公示"),
    ("010007", "工程建设", "中标合同"),
    ("009001", "政府采购", "采购公告"),
    ("009003", "政府采购", "结果公告"),
    ("009004", "政府采购", "更正公告"),
    ("013001", "其他", "招标公告"),
    ("013002", "其他", "补充通知"),
    ("013003", "其他", "招标答疑纪要"),
    ("013004", "其他", "中标候选人公示"),
    ("013005", "其他", "中标结果公示"),
    ("013007", "其他", "中标合同"),
]


def fetch_np_ggzy(days=30, max_pages=3):
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": NP_JO_BASE,
        "Referer": NP_JO_BASE + "/jo/",
    })
    url = NP_JO_BASE + "/EpointWebBuilder/frontAppAction.action?cmd=getPageInfoList"
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_ids = set()
    for cat_num, biz, ntype in NP_CATEGORIES:
        for page in range(1, max_pages + 1):
            form = {
                "categoryNum": cat_num,
                "siteGuid": NP_JO_SITE,
                "pageIndex": str(page),
                "controlName": "subpagelist",
            }
            try:
                r = s.post(url, data=form, timeout=25)
                data = r.json()
            except Exception as e:
                print(f"  [npjo] {ntype} 第{page}页失败: {e}")
                break
            # custom 是 JSON 字符串，需二次解析
            custom = data.get("custom")
            if not custom:
                break
            try:
                cc = json.loads(custom)
            except Exception:
                break
            infodata = cc.get("infodata") or []
            if not infodata:
                break
            page_cnt = 0
            all_old = True  # 本页是否全部超出时间范围
            for info in infodata:
                infoid = info.get("INFOID") or ""
                if infoid and infoid in seen_ids:
                    continue
                dt_str = info.get("infodate", "")
                try:
                    dt = datetime.strptime(dt_str, "%Y-%m-%d")
                except Exception:
                    dt = None
                if dt and dt < cutoff:
                    continue  # 超出时间范围，跳过
                all_old = False
                if infoid:
                    seen_ids.add(infoid)
                link = info.get("infourl", "")
                if link and not link.startswith("http"):
                    link = NP_JO_BASE + link
                pt = dt_str
                if len(pt) == 10:
                    pt = pt + " 00:00:00"
                items.append({
                    "source": "南平市公共资源交易平台(建瓯)", "source_code": "npjo",
                    "business_type": biz,
                    "title": (info.get("title") or "").strip(),
                    "url": link, "publish_time": pt,
                    "purchaser": "", "agency": "",
                    "platform": "",
                    "notice_type": ntype, "region": "建瓯",
                    "summary": biz + " " + ntype,
                    "budget": "",
                })
                page_cnt += 1
            print(f"  [npjo] {ntype} 第{page}页 命中 {page_cnt} 条")
            # 如果本页全部超出时间范围，不再翻页
            if all_old:
                break
            time.sleep(1.0)
        time.sleep(0.5)
    return items


# ============================================================
# 数据源5：工采通电子招投标交易平台  easy-prt.com  (SM4 ECB全链路加密)
#   接口: POST /gykj-bid/bid/portal/getProjectList
#   全链路SM4 ECB加密，密钥硬编码在前端JS中
#   工程类招投标为主，665+条建瓯项目
# ============================================================
GCT_SM4_KEY = bytes.fromhex("90bdd291004611ef87fc52540023e781")
GCT_TENDER_MAP = {
    "01": "公开招标", "02": "邀请招标", "03": "竞争性磋商",
    "04": "竞争性谈判", "05": "单一来源", "06": "询价",
    "10": "竞价", "99": "其他",
}
GCT_ANN_MAP = {
    "01": "采购公告", "02": "补充通知", "03": "更正公告",
    "04": "预成交公示", "05": "结果公告", "06": "流标公告",
    "07": "终止公告", "08": "结果更正公告",
}


def _gct_json_maybe_enc(text, sm4_decrypt=None):
    """工采通 GET 接口响应兼容解析：明文JSON与SM4密文hex均可
    （实测 getProjectContent 等GET接口响应有时明文有时密文）"""
    try:
        return json.loads(text)
    except Exception:
        pass
    if sm4_decrypt:
        try:
            return json.loads(sm4_decrypt(text))
        except Exception:
            pass
    return {}

# 工采通“允许分公司投标”检测结果缓存（按项目id，跨关键词去重，避免重复抓正文）
_GCT_BRANCH_CACHE = {}

# 建瓯市行政区划代码（工采通按地区过滤用）
GCT_JO_AREA_CODE = "350783"

def fetch_gct(keyword=KEYWORD, days=30, max_pages=20, area_code=""):
    """工采通电子招投标交易平台
    接口: POST /gykj-bid/bid/portal/getProjectList (SM4 ECB加密)
    密钥: 90bdd291004611ef87fc52540023e781 (前端JS硬编码)
    注：平台的 keyword 关键词仅匹配项目名称，招标人含“建瓯”但标题不含的会漏抳
        （如“2024年老旧小区改造项目(第二批)智慧安防工程”，招标人建瓯市住建局）。
        故另支持 area_code 传建瓯市行政代码（350783）按地区全量抓取，
        与关键词搜索互补，按项目id（seen_ids）去重。
    """
    def sm4_encrypt(data_str):
        sm4 = CryptSM4()
        sm4.set_key(GCT_SM4_KEY, SM4_ENCRYPT)
        data_bytes = data_str.encode("utf-8")
        pad_len = 16 - (len(data_bytes) % 16)
        data_bytes += bytes([pad_len] * pad_len)
        return sm4.crypt_ecb(data_bytes).hex()

    def sm4_decrypt(hex_str):
        sm4 = CryptSM4()
        sm4.set_key(GCT_SM4_KEY, SM4_DECRYPT)
        data_bytes = bytes.fromhex(hex_str)
        decrypted = sm4.crypt_ecb(data_bytes)
        pad_len = decrypted[-1]
        if 0 < pad_len <= 16 and all(b == pad_len for b in decrypted[-pad_len:]):
            decrypted = decrypted[:-pad_len]
        return decrypted.decode("utf-8")

    BASE = "https://easy-prt.com/gykjbid"
    HEADERS_GCT = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": "https://www.easy-prt.com",
        "Referer": "https://www.easy-prt.com/",
        "X-Platform-Id": "gct",
    }
    items = []
    s = requests.Session()
    s.headers.update(HEADERS_GCT)
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_ids = set()
    consecutive_old_pages = 0

    for page in range(1, max_pages + 1):
        params = {
            "pageNo": page, "pageSize": 20, "showTop": "1", "keyword": keyword,
        }
        if area_code:
            params["areaCode"] = area_code  # 按地区过滤（keyword仅匹配项目名称，会漏招标人含建瓯的项目）
        params["t"] = int(time.time() * 1000)
        encrypted = sm4_encrypt(json.dumps(params, separators=(',', ':'), ensure_ascii=False))
        try:
            r = s.post(
                f"{BASE}/gykj-bid/bid/portal/getProjectList",
                data=encrypted,
                headers={**HEADERS_GCT, "Content-Type": "application/json;"},
                timeout=25,
            )
            body = r.text.strip()
            data = json.loads(sm4_decrypt(body))
        except Exception as e:
            print(f"  [gct] 第{page}页失败: {e}")
            break
        result = data.get("result", {})
        records = result.get("records", [])
        if not records:
            break
        if page == 1:
            print(f"  [gct] 共 {result.get('total', '?')} 条")
        page_cnt = 0
        all_old = True
        for rec in records:
            rid = rec.get("id", "")
            if rid and rid in seen_ids:
                continue
            # 清理HTML高亮标签
            project_name = re.sub(r'<[^>]+>', '', rec.get("projectName", ""))
            tenderee = re.sub(r'<[^>]+>', '', rec.get("tendereeName", ""))
            # 时间解析
            release_time = rec.get("releaseTime", "")
            try:
                dt = datetime.strptime(release_time[:10], "%Y-%m-%d")
            except Exception:
                dt = None
            if dt and dt < cutoff:
                continue
            all_old = False
            if rid:
                seen_ids.add(rid)
            # 公告类型：取第一条公告的类型
            notice_type = ""
            ann_list = rec.get("announcementList", [])
            if ann_list:
                ann_dt = ann_list[0].get("announcementDetailType", "")
                notice_type = GCT_ANN_MAP.get(ann_dt, "")
            # 招标方式
            tender_code = rec.get("tenderType", "")
            tender_name = GCT_TENDER_MAP.get(tender_code, "")
            # 发布时间格式化
            pt = release_time[:19] if release_time else ""
            if len(pt) == 10:
                pt += " 00:00:00"
            # 构造详情URL（前端SPA页面路由，浏览器打开后自动渲染项目详情）
            detail_url = f"https://www.easy-prt.com/mobile-project?id={rid}" if rid else ""
            # 地区
            region = rec.get("areaName") or rec.get("cityName") or rec.get("provinceName") or ""
            # 摘要
            summary_parts = [t for t in [tender_name, rec.get("budget", ""), region] if t]
            # 重点商机检测：抓取各公告正文，检测“允许分支机构以分公司名义参与投标”条款
            # （银行、保险、石油石化、电力、电信等行业分公司可直接投标，如电信建瓯分公司）
            branch_bid = 0
            if rid and rid not in _GCT_BRANCH_CACHE:
                _GCT_BRANCH_CACHE[rid] = 0
                for _ann in (rec.get("announcementList") or []):
                    _cid = _ann.get("contentId")
                    if not _cid:
                        continue
                    try:
                        r3 = s.get(f"{BASE}/gykj-bid/bid/portal/getProjectContent",
                                   params={"contentId": _cid}, headers=HEADERS_GCT, timeout=15)
                        d3 = _gct_json_maybe_enc(r3.text.strip(), sm4_decrypt)
                        if detect_branch_bid(((d3.get("result") or {}).get("content")) or ""):
                            _GCT_BRANCH_CACHE[rid] = 1
                            break
                        time.sleep(0.2)  # 温和限速
                    except Exception:
                        continue
            if _GCT_BRANCH_CACHE.get(rid):
                branch_bid = 1
            items.append({
                "source": "工采通电子招投标交易平台", "source_code": "gct",
                "business_type": "工程建设",
                "title": project_name.strip(),
                "url": detail_url, "publish_time": pt,
                "purchaser": tenderee.strip(), "agency": "",
                "platform": "工采通",
                "notice_type": notice_type, "region": region or "福建",
                "summary": " ".join(summary_parts),
                "budget": _format_gct_budget(rec.get("budget", "")),
                **({"branch_bid": 1} if branch_bid else {}),
            })
            page_cnt += 1
        print(f"  [gct] 第{page}页 命中 {page_cnt} 条")
        # 终止逻辑：平台列表含"置顶/编辑"导致非严格时间倒序的混排块
        # （实测第4~8页全为旧数据、第9~10页又出现近期项目），单页全旧不代表后面没有窗口内项目。
        # 关键词通道：连续6页全旧才停（快速通道）；地区通道：翻到底（可靠优先）。
        if all_old:
            consecutive_old_pages += 1
            if not area_code and consecutive_old_pages >= 6:
                break
        else:
            consecutive_old_pages = 0
        # 服务端每页实际最多只回12条（pageSize参数上限被忽略），按12累计判断是否翻完
        total = result.get("total", 0)
        if len(records) < 12 or page * 12 >= total:
            break
        time.sleep(0.5 if area_code else 1.0)
    return items


def fetch_fjzfcg(days=30, max_pages=5):
    """福建省政府采购网（RSA+MD5加密已逆向）
    接口: GET /gpcms/rest/web/v2/info/selectInfoMoreChannel
    加密: nsssjss=RSA(url_path+$$+timestamp), sign=MD5(SHA1(timestamp+url_path+salt))
    """
    RSA_PUB_B64 = (
        "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCS2TZDs5+orLYCL5SsJ54+bPCVs1ZQ"
        "QwP2RoPkFQF2jcT0HnNNT8ZoQgJTrGwNi5QNTBDoHC4oJesAVYe6DoxXS9Nls8WbGE8Z"
        "NgOC5tVv1WVjyBw7k2x72C/qjPoyo/kO7TYl6Qnu4jqW/ImLoup/nsJppUznF0YgbyU/"
        "dFFNBQIDAQAB"
    )
    SALT = "bosssoft_platform_095285"
    FJ_BASE = "https://zfcg.czt.fujian.gov.cn"
    API_PATH = "/gpcms/rest/web/v2/info/selectInfoMoreChannel"
    SITE_ID = "d36a6e8b-4363-4b52-a00b-79ca47033923"
    CHANNEL = "f582600e-065d-4f35-8966-48a33fa93863"
    JO_CODE = "350783"  # 建瓯市地区编码

    # 公告类型: (noticeType, 业务类型, 公告类型名)
    NOTICE_TYPES = [
        ("59", "政府采购", "采购意向公开"),
        ("00101", "政府采购", "采购公告"),
        ("001021,001022,001023,001024,001025,001026,001029,001004,001006", "政府采购", "结果公告"),
        ("001031,001032", "政府采购", "更正公告"),
        ("001054,001033,00105K", "政府采购", "合同公示"),
        ("001051", "政府采购", "单一来源公示"),
    ]

    def make_headers(url_path):
        ts = str(int(time.time() * 1000))
        # nsssjss = RSA加密(url_path + "$$" + timestamp)
        plaintext = f"{url_path}$${ts}"
        b64 = RSA_PUB_B64
        pem = "-----BEGIN PUBLIC KEY-----\n"
        for i in range(0, len(b64), 64):
            pem += b64[i:i+64] + "\n"
        pem += "-----END PUBLIC KEY-----"
        rsa_key = RSA.import_key(pem)
        cipher = PKCS1_v1_5.new(rsa_key)
        encrypted = cipher.encrypt(plaintext.encode("utf-8"))
        nsssjss = base64.b64encode(encrypted).decode("utf-8")
        # sign = MD5(SHA1(timestamp + "_" + url_path + "_" + salt))
        sha1_input = f"{ts}_{url_path}_{SALT}"
        sha1_result = hashlib.sha1(sha1_input.encode("utf-8")).hexdigest()
        sign = hashlib.md5(sha1_result.encode("utf-8")).hexdigest()
        return {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": FJ_BASE + "/",
            "Origin": FJ_BASE,
            "nsssjss": nsssjss, "sign": sign, "time": ts, "url": url_path,
        }

    items = []
    s = requests.Session()
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_ids = set()

    for nt_code, biz, nt_name in NOTICE_TYPES:
        for page in range(1, max_pages + 1):
            ts = str(int(time.time() * 1000))
            headers = make_headers(API_PATH)
            params = {
                "siteId": SITE_ID, "channel": CHANNEL,
                "currPage": str(page), "pageSize": "20",
                "regionCode": JO_CODE, "noticeType": nt_code,
                "cityOrArea": "", "_t": ts,
            }
            try:
                r = s.get(FJ_BASE + API_PATH, headers=headers, params=params, timeout=30)
                data = r.json()
            except Exception as e:
                print(f"  [fjzfcg] {nt_name} 第{page}页失败: {e}")
                break
            if data.get("code") != "200":
                print(f"  [fjzfcg] {nt_name} 返回错误: {data.get('msg','?')}")
                break
            rows = (data.get("data") or {}).get("rows") or []
            if not rows:
                break
            page_cnt = 0
            all_old = True
            for row in rows:
                rid = row.get("id") or row.get("noticeId") or ""
                if rid and rid in seen_ids:
                    continue
                # 时间解析
                nt = row.get("noticeTime", "")
                try:
                    dt = datetime.strptime(nt[:19], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    try:
                        dt = datetime.strptime(nt[:10], "%Y-%m-%d")
                    except Exception:
                        dt = None
                if dt and dt < cutoff:
                    continue
                all_old = False
                if rid:
                    seen_ids.add(rid)
                pt = nt[:19] if nt else ""
                if len(pt) == 10:
                    pt += " 00:00:00"
                # 构造详情URL —— Vue Router history模式，base="/maincms-web/"，路由名/articleDetail
                # analysis: 福建省fjRouters含 /articleDetail 路由（非articleNm、非/article）
                #           列表组件rowClick -> $router.resolve({path:"/articleDetail", query:{type:"notice", id, planId, channel, soure:"ggxx"}}).href
                #           history模式+base生成: /maincms-web/articleDetail?type=notice&id=xxx
                #           articleDetail组件mounted() 读取query.type，type=notice调getNoticeInfo()，否则调getArticleInfo()，均通过id加载内容
                rid_for_url = row.get("id") or rid
                if row.get("noticeDetailUrl"):
                    detail_url = row["noticeDetailUrl"]
                elif rid_for_url:
                    # channel固定为福建省政府采购频道ID，soure=ggxx表示政府采购信息
                    query_str = f"type=notice&id={rid_for_url}&soure=ggxx&channel={CHANNEL}"
                    # planId=openTenderCode，供"相关公告"跳转使用
                    otc = row.get("openTenderCode") or ""
                    if otc:
                        query_str += f"&planId={otc}"
                    detail_url = FJ_BASE + "/maincms-web/articleDetail?" + query_str
                else:
                    detail_url = ""
                items.append({
                    "source": "福建省政府采购网", "source_code": "fjzfcg",
                    "business_type": biz,
                    "title": (row.get("title") or "").strip(),
                    "url": detail_url, "publish_time": pt,
                    "purchaser": row.get("purchaser", ""),
                    "agency": row.get("agency", ""),
                    "platform": "",
                    "notice_type": nt_name, "region": row.get("regionName", "建瓯"),
                    "summary": (row.get("description") or "")[:200],
                    "budget": _format_fjzfcg_budget(row.get("budget", "")),
                })
                page_cnt += 1
            total = (data.get("data") or {}).get("total", 0)
            if page == 1:
                print(f"  [fjzfcg] {nt_name} 共 {total} 条, 本页命中 {page_cnt} 条")
            else:
                print(f"  [fjzfcg] {nt_name} 第{page}页 命中 {page_cnt} 条")
            if all_old or page * 20 >= total:
                break
            time.sleep(1.5)
        time.sleep(0.8)
    return items


def fetch_xzfw(keyword=KEYWORD, days=30, max_pages=10):
    """南平市行政服务中心 - 办件公示（建瓯板块）
    接口: GET /bjgk.action?fn=bjgk&QXcode=350783&page=N
    HTML页面解析，支持按部门过滤(dept_unid)和按名称搜索(cname)
    详情: /www/jsp/bjgk/bjgkDetail_quxian.jsp?projid=xxx
    """
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    NP_XZFW_BASE = "https://xzfw.np.gov.cn"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": NP_XZFW_BASE + "/bjgk.action?fn=bjgk&QXcode=350783",
    })
    s.verify = False
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_ids = set()

    for page in range(1, max_pages + 1):
        params = {"fn": "bjgk", "QXcode": "350783", "page": str(page)}
        try:
            r = s.get(NP_XZFW_BASE + "/bjgk.action", params=params, timeout=25)
            r.encoding = r.apparent_encoding or "utf-8"
        except Exception as e:
            print(f"  [xzfw] 第{page}页请求失败: {e}")
            break
        soup = BeautifulSoup(r.text, "lxml")
        # 办件列表在表格中: <tr> 每行一个办件
        rows = soup.select("table tr")
        if not rows:
            # 也尝试从列表区域解析
            rows = soup.select(".lw-mainT-rt tr")
        page_cnt = 0
        for row in rows:
            cells = row.find_all("td")
            if len(cells) < 2:
                continue
            # 通常: 办件号 | 办件名称 | ...  或仅办件号和名称
            texts = [c.get_text(strip=True) for c in cells]
            # 找包含建瓯/关键词的单元格
            proj_name = ""
            proj_id = texts[0] if texts else ""
            # 尝试从链接中获取办件名和详情URL
            links = row.find_all("a", href=True)
            detail_url = ""
            for a in links:
                href = a.get("href", "")
                onclick = a.get("onclick", "")
                # 详情链接: onclick="detail('projid')" 或 href包含projid
                m_id = re.search(r"detail\(['\"]([^'\"]+)['\"]\)", onclick)
                if m_id:
                    pid = m_id.group(1)
                    detail_url = NP_XZFW_BASE + f"/www/jsp/bjgk/bjgkDetail_quxian.jsp?projid={pid}"
                    proj_id = pid
                if "bjgkDetail" in href:
                    if not href.startswith("http"):
                        href = NP_XZFW_BASE + href
                    detail_url = href
                    m_pid = re.search(r'projid=([^&]+)', href)
                    if m_pid:
                        proj_id = m_pid.group(1)
                # 办件名称
                link_text = a.get_text(strip=True)
                if link_text and len(link_text) > len(proj_name):
                    proj_name = link_text
            if not proj_name and len(texts) > 1:
                proj_name = texts[1] if len(texts) > 1 else texts[0]
            # 过滤: 仅收录含建瓯关键词的办件
            if not proj_name or not any(kw in proj_name for kw in ALL_KEYWORDS):
                # 也检查其他单元格
                all_text = " ".join(texts)
                if not any(kw in all_text for kw in ALL_KEYWORDS):
                    continue
                if not proj_name:
                    proj_name = all_text[:80]
            # 去重
            dedup_key = proj_id or proj_name
            if dedup_key in seen_ids:
                continue
            seen_ids.add(dedup_key)
            # 发布时间: 尝试从表格中提取
            publish_time = ""
            for t in texts:
                m_dt = re.search(r'(\d{4}[-/]\d{2}[-/]\d{2})', t)
                if m_dt:
                    publish_time = m_dt.group(1).replace("/", "-")
                    if len(publish_time) == 10:
                        publish_time += " 00:00:00"
                    break
            items.append({
                "source": "南平市行政服务中心(建瓯)", "source_code": "xzfw",
                "business_type": "项目审批",
                "title": proj_name.strip(),
                "url": detail_url, "publish_time": publish_time,
                "purchaser": "", "agency": "",
                "platform": "南平市行政服务中心",
                "notice_type": "办件公示", "region": "建瓯",
                "summary": "项目审批办件公示",
                "budget": "",
            })
            page_cnt += 1
        print(f"  [xzfw] 第{page}页 命中 {page_cnt} 条")
        if page_cnt == 0 and page > 1:
            break
        time.sleep(1.0)
    return items


def fetch_jo_gov(keyword=KEYWORD, days=30, max_pages=8):
    """建瓯市人民政府网 - 公示公告栏目（含项目审批/批复/立项/初步设计审批等）
    栏目URL: http://jo.gov.cn/cms/html/joszfwz/gsgg/index.html
    翻页URL: /cms/sitemanage/index.shtml?siteId=30160281679820000&page=N （每页20条，共99页）
    反爬机制: 首次请求返回JS，JS解码后设置 __rt__ cookie，2秒后刷新才能获取真实内容
    备注: 翻全部99页会超时(>10分钟)，本函数只翻前 max_pages 页覆盖近1-2个月公告
    """
    JO_BASE = "http://jo.gov.cn"
    SITE_ID = "30160281679820000"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": JO_BASE + "/cms/html/joszfwz/gsgg/index.html",
    })
    s.verify = False
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_urls = set()

    def solve_antibot(text):
        """解析反爬JS中的3段编码，设置__rt__ cookie"""
        m1 = re.search(r"'([^']+)'\.replace\(/#\u200c#/g,\s*'%'\)", text)
        m2 = re.search(r"'([^']+)'\.replace\(/!\u200c!/g,\s*'%'\)", text)
        m3 = re.search(r"'([^']+)'\.replace\(/@\u200c@/g,\s*'%'\)", text)
        if m1 and m2 and m3:
            v1 = m1.group(1).replace("#\u200c#", "%")
            v2 = m2.group(1).replace("!\u200c!", "%")
            v3 = m3.group(1).replace("@\u200c@", "%")
            value = urllib.parse.unquote(v1) + urllib.parse.unquote(v2) + urllib.parse.unquote(v3)
            s.cookies.set("__rt__", value, domain="jo.gov.cn", path="/")
            return True
        return False

    def get_page(url):
        """获取一页列表，自动处理反爬cookie"""
        try:
            r = s.get(url, timeout=20)
        except Exception:
            return ""
        r.encoding = "utf-8"
        # 首次请求可能返回反爬JS
        if "window.location.reload" in r.text or len(r.text) < 1000:
            if solve_antibot(r.text):
                time.sleep(2.5)
                try:
                    r = s.get(url, timeout=20)
                    r.encoding = "utf-8"
                except Exception:
                    return ""
        return r.text

    for page in range(1, max_pages + 1):
        url = f"{JO_BASE}/cms/sitemanage/index.shtml?siteId={SITE_ID}&page={page}"
        html = get_page(url)
        if not html or "list-content" not in html:
            print(f"  [jogov] 第{page}页获取失败或格式异常")
            break
        # 标准正则解析: <LI><SPAN class="list-content"><A href="...">标题</A></SPAN><SPAN class="list-time">日期</SPAN></LI>
        rows = re.findall(
            r'<li><span class="list-content"><a[^>]*href="([^"]+)"[^>]*>([^<]+)</a></span>'
            r'<span class="list-time">([^<]+)</span></li>', html, re.I)
        if not rows:
            # 宽松备用正则
            rows = re.findall(
                r'href="(/cms/html/joszfwz/[^"]+)"[^>]*target="_blank">([^<]+)</a></span>'
                r'<span class="list-time">([^<]+)</span>', html, re.I)
        if not rows:
            print(f"  [jogov] 第{page}页无列表项")
            break
        page_cnt = 0
        all_old = True
        for link, title, date_str in rows:
            title = title.strip()
            date_str = date_str.strip()
            # 时间过滤
            try:
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
            except Exception:
                dt = None
            if dt and dt < cutoff:
                continue
            all_old = False
            if link in seen_urls:
                continue
            seen_urls.add(link)
            if not link.startswith("http"):
                link = JO_BASE + link
            pt = date_str[:10]
            if len(pt) == 10:
                pt += " 00:00:00"
            items.append({
                "source": "建瓯市人民政府网", "source_code": "jogov",
                "business_type": "公示公告",
                "title": title,
                "url": link, "publish_time": pt,
                "purchaser": "", "agency": "",
                "platform": "建瓯市人民政府网",
                "notice_type": "公示公告", "region": "建瓯",
                "summary": "",
                "budget": "",
            })
            page_cnt += 1
        print(f"  [jogov] 第{page}页 命中 {page_cnt} 条")
        if all_old:
            break
        time.sleep(1.0)
    return items


def fetch_jo_gov_pzfwxx(keyword=KEYWORD, days=30, max_pages=6):
    """建瓯市人民政府网 - 项目批准服务和结果信息栏目
    栏目URL: http://jo.gov.cn/cms/html/joszfwz/pzfwxx/index.html
    翻页URL: /cms/sitemanage/index.shtml?siteId=430510549901230000&page=N （每页20条，共6页102条）
    内容: 建设工程规划许可证/建设用地规划许可证批后公示、项目批准服务等
    反爬机制: 与公示公告栏目相同（__rt__ cookie），复用 jogov 逻辑
    """
    JO_BASE = "http://jo.gov.cn"
    SITE_ID = "430510549901230000"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": JO_BASE + "/cms/html/joszfwz/pzfwxx/index.html",
    })
    s.verify = False
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_urls = set()

    def solve_antibot(text):
        m1 = re.search(r"'([^']+)'\.replace\(/#\u200c#/g,\s*'%'\)", text)
        m2 = re.search(r"'([^']+)'\.replace\(/!\u200c!/g,\s*'%'\)", text)
        m3 = re.search(r"'([^']+)'\.replace\(/@\u200c@/g,\s*'%'\)", text)
        if m1 and m2 and m3:
            v1 = m1.group(1).replace("#\u200c#", "%")
            v2 = m2.group(1).replace("!\u200c!", "%")
            v3 = m3.group(1).replace("@\u200c@", "%")
            value = urllib.parse.unquote(v1) + urllib.parse.unquote(v2) + urllib.parse.unquote(v3)
            s.cookies.set("__rt__", value, domain="jo.gov.cn", path="/")
            return True
        return False

    def get_page(url):
        try:
            r = s.get(url, timeout=20)
        except Exception:
            return ""
        r.encoding = "utf-8"
        if "window.location.reload" in r.text or len(r.text) < 1000:
            if solve_antibot(r.text):
                time.sleep(2.5)
                try:
                    r = s.get(url, timeout=20)
                    r.encoding = "utf-8"
                except Exception:
                    return ""
        return r.text

    for page in range(1, max_pages + 1):
        url = f"{JO_BASE}/cms/sitemanage/index.shtml?siteId={SITE_ID}&page={page}"
        html = get_page(url)
        if not html or "list-content" not in html:
            print(f"  [jogovpz] 第{page}页获取失败或格式异常")
            break
        rows = re.findall(
            r'<li><span class="list-content"><a[^>]*href="([^"]+)"[^>]*>([^<]+)</a></span>'
            r'<span class="list-time">([^<]+)</span></li>', html, re.I)
        if not rows:
            rows = re.findall(
                r'href="(/cms/html/joszfwz/[^"]+)"[^>]*target="_blank">([^<]+)</a></span>'
                r'<span class="list-time">([^<]+)</span>', html, re.I)
        if not rows:
            print(f"  [jogovpz] 第{page}页无列表项")
            break
        page_cnt = 0
        all_old = True
        for link, title, date_str in rows:
            title = title.strip().replace("&nbsp;", "").replace("&middot;", "·")
            date_str = date_str.strip()
            try:
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
            except Exception:
                dt = None
            if dt and dt < cutoff:
                continue
            all_old = False
            if link in seen_urls:
                continue
            seen_urls.add(link)
            # 清理HTML实体
            link = link.replace("&amp;", "&")
            if not link.startswith("http"):
                link = JO_BASE + link
            pt = date_str[:10]
            if len(pt) == 10:
                pt += " 00:00:00"
            items.append({
                "source": "建瓯市人民政府网(项目批准)", "source_code": "jogovpz",
                "business_type": "项目审批",
                "title": title,
                "url": link, "publish_time": pt,
                "purchaser": "", "agency": "",
                "platform": "建瓯市人民政府网",
                "notice_type": "项目批准公示", "region": "建瓯",
                "summary": "",
                "budget": "",
            })
            page_cnt += 1
        print(f"  [jogovpz] 第{page}页 命中 {page_cnt} 条")
        if all_old:
            break
        time.sleep(1.0)
    return items


def fetch_fjtzxm(keyword=KEYWORD, days=30, max_pages=10):
    """福建省投资项目在线审批监管平台 - 申报动态列表（建瓯）
    接口: GET https://120.35.29.78/eap/credit.showProjectInfo?MapDivision=350783&page=N
    内容: 项目申报动态（项目名称/项目代码/报建编号/申报时间/所属地区/项目类型）
    说明: 列表公开可访问；搜索功能有滑动验证码保护，仅抓地区列表
         详情页(credit.publicShow)含"批准结果信息"但需项目代码，列表已含代码可进一步抓取
    """
    BASE = "https://120.35.29.78"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/eap/credit.searchMsg?MapDivision=350783",
    })
    s.verify = False
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_codes = set()

    for page in range(1, max_pages + 1):
        url = f"{BASE}/eap/credit.showProjectInfo?MapDivision=350783&page={page}"
        try:
            r = s.get(url, timeout=25)
            r.encoding = "utf-8"
        except Exception as e:
            print(f"  [fjtzxm] 第{page}页请求失败: {e}")
            break
        # 解析列表行: <tr class="project" onclick="applyproject('CODE','0')">
        rows = re.findall(
            r"""<tr class="project"\s+onclick="applyproject\('([^']+)'\s*,\s*'[^']*'\)">"""
            r"""(.*?)</tr>""",
            r.text, re.S)
        if not rows:
            print(f"  [fjtzxm] 第{page}页无列表项")
            break
        page_cnt = 0
        all_old = True
        for proj_code, row_html in rows:
            # 提取各列: 项目名称/项目代码/报建编号/申报时间/所属地区/项目类型
            cells = re.findall(r'<td[^>]*>(.*?)</td>', row_html, re.S)
            cells = [re.sub(r'<[^>]+>', '', c).strip() for c in cells]
            if len(cells) < 6:
                continue
            proj_name = cells[0]
            proj_code_in_cell = cells[1]
            report_id = cells[2]
            date_str = cells[3]
            region_str = cells[4]
            proj_type = cells[5]
            # 时间过滤
            try:
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
            except Exception:
                dt = None
            if dt and dt < cutoff:
                continue
            all_old = False
            if proj_code in seen_codes:
                continue
            seen_codes.add(proj_code)
            pt = date_str[:10]
            if len(pt) == 10:
                pt += " 00:00:00"
            detail_url = f"{BASE}/eap/credit.publicShow?projectcode={proj_code}&biaoji=0"
            items.append({
                "source": "福建省投资项目在线审批监管平台", "source_code": "fjtzxm",
                "business_type": "项目审批",
                "title": proj_name,
                "url": detail_url, "publish_time": pt,
                "purchaser": "", "agency": "",
                "platform": "福建省投资项目在线审批监管平台",
                "notice_type": f"项目申报({proj_type})", "region": "建瓯",
                "summary": f"项目代码:{proj_code_in_cell} 报建编号:{report_id} 类型:{proj_type} 地区:{region_str}",
                "budget": "",
            })
            page_cnt += 1
        print(f"  [fjtzxm] 第{page}页 命中 {page_cnt} 条")
        if all_old:
            break
        time.sleep(1.0)
    return items


def fetch_joslyy(keyword=KEYWORD, days=30, max_pages=5):
    """建瓯市立医院官网 - 采购公告栏目
    栏目URL: https://www.joslyy.com/doc/release?resourceId=10131&resourceType=2
    翻页URL: &page=N （每页约12条，共47页）
    内容: 医院采购公告（市场调研/采购公告/成交公告/结果公告等）
    详情页: resourceId=<id>&resourceType=3 （列表页为 resourceType=2）
    特点: 服务端渲染HTML，无反爬；摘要含"中标（成交）金额"等，可提取预算
    """
    BASE = "https://www.joslyy.com"
    LIST_PATH = "/doc/release?resourceId=10131&resourceType=2"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/",
    })
    s.verify = False
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_urls = set()

    for page in range(1, max_pages + 1):
        url = f"{BASE}{LIST_PATH}&page={page}"
        try:
            r = s.get(url, timeout=25)
            r.encoding = "utf-8"
        except Exception as e:
            print(f"  [joslyy] 第{page}页请求失败: {e}")
            break
        soup = BeautifulSoup(r.text, "lxml")
        lis = soup.select("ul.inside_list li")
        if not lis:
            print(f"  [joslyy] 第{page}页无列表项")
            break
        page_cnt = 0
        all_old = True
        for li in lis:
            title_el = li.select_one("div.title")
            a = li.find("a", href=True)
            if not title_el or not a:
                continue
            title = title_el.get_text(strip=True)
            link = a["href"]
            if not link.startswith("http"):
                link = BASE + link
            # 摘要（含项目编号、成交金额等）
            con_el = li.select_one("p.con")
            summary = con_el.get_text(strip=True) if con_el else ""
            # 发布时间: <span class="doc_list_published">发布时间：2026-08-04</span>
            pub_el = li.select_one("span.doc_list_published")
            pub_text = pub_el.get_text(strip=True) if pub_el else ""
            m = re.search(r'(\d{4}-\d{2}-\d{2})', pub_text)
            date_str = m.group(1) if m else ""
            if not date_str:
                continue
            try:
                dt = datetime.strptime(date_str, "%Y-%m-%d")
            except Exception:
                continue
            if dt and dt < cutoff:
                continue
            all_old = False
            if link in seen_urls:
                continue
            seen_urls.add(link)
            pt = date_str[:10]
            if len(pt) == 10:
                pt += " 00:00:00"
            # 公告类型：按标题关键词区分
            notice_type = "采购公告"
            if any(k in title for k in ("成交公告", "结果公告")):
                notice_type = "结果公告"
            elif any(k in title for k in ("采购公告", "询价公告", "调研公告", "市场调研")):
                notice_type = "采购公告"
            elif "更正" in title:
                notice_type = "更正公告"
            # 金额提取：先走通用正则，取不到时从摘要中匹配"数字+元"（摘要被压缩成一行时通用正则会失效）
            budget = _extract_budget_from_text(summary)
            if not budget:
                m_bud = re.search(r'([\d,]+\.?\d*)\s*元', summary)
                if m_bud:
                    try:
                        budget = _format_amount(float(m_bud.group(1).replace(',', '')))
                    except ValueError:
                        pass
            items.append({
                "source": "建瓯市立医院", "source_code": "joslyy",
                "business_type": "政府采购",
                "title": title,
                "url": link, "publish_time": pt,
                "purchaser": "建瓯市立医院", "agency": "",
                "platform": "建瓯市立医院官网",
                "notice_type": notice_type, "region": "建瓯",
                "summary": summary,
                "budget": budget,
            })
            page_cnt += 1
        print(f"  [joslyy] 第{page}页 命中 {page_cnt} 条")
        if all_old:
            break
        time.sleep(1.0)
    return items


# ============================================================
# 数据源11：龙集采(建设银行采购平台) ibuy.ccb.com  (静态JSON分页接口)
#   接口: GET /json/contentFile/{channelId}/{page}.json?t={YYYYMMDDHH}{floor(min/10)*10}
#   每页1000条，按发布时间倒序；无鉴权/无反爬
#   栏目: 355招标公告/356资格预审/357变更公告/358中标候选人/359中标结果/360供应商征集/379其他/353采购公开信息
#   筛选: 仅保留建瓯相关(title含"建瓯" 或 area含"建瓯")
# ============================================================
def fetch_ccb(keyword=KEYWORD, days=30):
    """龙集采(建设银行采购平台) ibuy.ccb.com
    JSON静态文件: /json/contentFile/{channelId}/{page}.json?t={timestamp}
    每页1000条, 按发布时间倒序; 无鉴权
    筛选: 仅保留建瓯相关(title含'建瓯' 或 area含'建瓯')
    """
    BASE = "https://ibuy.ccb.com"
    items = []
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Referer": BASE + "/cms/index.html",
    })
    cutoff = datetime.now() - timedelta(days=days - 1)
    seen_ids = set()

    CCB_CHANNELS = [
        ("355", "招标公告", 2),
        ("356", "资格预审公告", 1),
        ("357", "变更公告", 2),
        ("358", "中标候选人公示", 2),
        ("359", "中标结果公示", 2),
        ("360", "供应商征集", 2),
        ("379", "其他公告", 1),
        ("353", "采购公开信息", 2),
    ]

    for cid, cname, max_pages in CCB_CHANNELS:
        for page in range(1, max_pages + 1):
            now = datetime.now()
            min_val = 10 * (now.minute // 10)
            t = now.strftime("%Y%m%d%H") + str(min_val).zfill(2)
            url = f"{BASE}/json/contentFile/{cid}/{page}.json?t={t}"
            try:
                r = s.get(url, timeout=20)
                data = r.json()
            except Exception as e:
                print(f"  [ccb] {cname} 第{page}页失败: {e}")
                break
            if not data:
                break
            page_cnt = 0
            for rec in data:
                rid = rec.get("id", "")
                if rid and rid in seen_ids:
                    continue
                area = rec.get("area", "") or ""
                title = rec.get("title", "") or ""
                # 筛选: 仅保留建瓯相关(title含建瓯 或 area含建瓯)
                if "建瓯" not in area and not any(kw in title for kw in ALL_KEYWORDS):
                    continue
                # 时间过滤
                release_date = rec.get("releaseDate", "") or ""
                try:
                    dt = datetime.strptime(release_date[:19], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    try:
                        dt = datetime.strptime(release_date[:10], "%Y-%m-%d")
                    except Exception:
                        dt = None
                if dt and dt < cutoff:
                    continue
                if rid:
                    seen_ids.add(rid)
                pt = release_date[:19] if release_date else ""
                if len(pt) == 10:
                    pt += " 00:00:00"
                detail_url = f"{BASE}/cms/index.html#/content?pId={cid}&id={rid}"
                items.append({
                    "source": "龙集采(建设银行)", "source_code": "ccb",
                    "business_type": "金融采购",
                    "title": title.strip(),
                    "url": detail_url, "publish_time": pt,
                    "purchaser": rec.get("ptInst", "") or rec.get("releaseInst", ""),
                    "agency": "",
                    "platform": "龙集采",
                    "notice_type": cname,
                    "region": area or "福建",
                    "summary": f"{cname} {rec.get('ptInst', '')}",
                    "budget": "",
                })
                page_cnt += 1
            print(f"  [ccb] {cname} 第{page}页 命中 {page_cnt} 条")
            if len(data) < 1000:
                break
            time.sleep(0.8)
        time.sleep(0.5)
    return items


def main():
    print("=" * 56)
    ccgp = []
    for kw in ALL_KEYWORDS:
        print(f"\n[1/12] 抓取中国政府采购网 (关键词: {kw}, 近7天) ...")
        ccgp += fetch_ccgp(keyword=kw)
    ggzy = []
    for kw in ALL_KEYWORDS:
        print(f"\n[2/12] 抓取全国公共资源交易平台 (关键词: {kw}, 近30天) ...")
        ggzy += fetch_ggzy(keyword=kw, days=30)
    print("\n[3/12] 抓取南平市公共资源交易平台-建瓯板块 (近30天) ...")
    npjo = fetch_np_ggzy(days=30)
    print("\n[4/12] 抓取福建省政府采购网 (建瓯, 近30天) ...")
    fjzfcg = fetch_fjzfcg(days=30)
    gct = []
    for kw in ALL_KEYWORDS:
        print(f"\n[5/12] 抓取工采通电子招投标交易平台 (关键词: {kw}, 近30天) ...")
        gct += fetch_gct(keyword=kw, days=30)
    # 工采通补充通道：按建瓯地区全量抓取（关键词搜索仅匹配项目名称，
    # 招标人含"建瓯"但标题不含的项目会漏，如"2024年老旧小区改造项目(第二批)智慧安防工程"）
    print("\n[5/12] 抓取工采通电子招投标交易平台 (建瓯地区全量, 近30天) ...")
    gct += fetch_gct(keyword="", days=30, area_code=GCT_JO_AREA_CODE, max_pages=80)
    print("\n[6/12] 抓取南平市行政服务中心-建瓯办件公示 (近30天) ...")
    xzfw = fetch_xzfw(days=30)
    print("\n[7/12] 抓取建瓯市人民政府网-公示公告 (近30天) ...")
    jogov = fetch_jo_gov(days=30)
    print("\n[8/12] 抓取建瓯市人民政府网-项目批准服务和结果信息 (近30天) ...")
    jogovpz = fetch_jo_gov_pzfwxx(days=30)
    print("\n[9/12] 抓取福建省投资项目在线审批监管平台-建瓯 (近30天) ...")
    fjtzxm = fetch_fjtzxm(days=30)
    print("\n[10/12] 抓取建瓯市立医院-采购公告 (近30天) ...")
    joslyy = fetch_joslyy(days=30)
    print("\n[11/12] 抓取龙集采-建设银行采购平台 (福建/建瓯, 近30天) ...")
    ccb = fetch_ccb(days=30)

    all_items = ccgp + ggzy + npjo + fjzfcg + gct + xzfw + jogov + jogovpz + fjtzxm + joslyy + ccb
    # 跨源去重：归一化标题 + 发布日期 相同视为同一条，合并两条记录的非空字段
    def merge_item(old, new):
        """合并两条记录，逐字段取非空值；来源合并标注（去重，避免相同来源重复拼接）"""
        merged = dict(old)
        for k, v in new.items():
            if not merged.get(k) and v:
                merged[k] = v
        # 来源合并标识（去重，避免相同来源重复拼接）
        if old.get("source_code") and new.get("source_code") and old["source_code"] != new["source_code"]:
            old_codes = set(old["source_code"].split("+"))
            new_codes = set(new["source_code"].split("+"))
            all_codes = old_codes | new_codes
            code_map = {"ccgp": "中国政府采购网", "ggzy": "全国公共资源交易平台", "npjo": "南平市公共资源交易平台(建瓯)", "fjzfcg": "福建省政府采购网", "gct": "工采通电子招投标交易平台", "xzfw": "南平市行政服务中心(建瓯)", "jogov": "建瓯市人民政府网", "jogovpz": "建瓯市人民政府网(项目批准)", "fjtzxm": "福建省投资项目在线审批监管平台", "joslyy": "建瓯市立医院", "ccb": "龙集采(建设银行)"}
            merged["source"] = " / ".join(
                code_map.get(c, c) for c in sorted(all_codes) if c in code_map)
            merged["source_code"] = "+".join(sorted(all_codes))
        # 摘要取较长者（信息更全）
        if len(new.get("summary", "")) > len(old.get("summary", "")):
            merged["summary"] = new["summary"]
        # 金额取非空值
        if not merged.get("budget") and new.get("budget"):
            merged["budget"] = new["budget"]
        return merged

    seen, dedup = {}, []
    for it in all_items:
        key = norm_title(it["title"]) + "|" + (it["publish_time"] or "")[:10]
        if key in seen:
            dedup[seen[key]] = merge_item(dedup[seen[key]], it)
            continue
        seen[key] = len(dedup)
        dedup.append(it)
    dedup.sort(key=lambda x: x.get("publish_time", ""), reverse=True)

    # 信息化项目分类（去重后统一标注，供前端按领域筛选）
    # “允许分支机构（分公司）参与投标”条款检测：工采通源已在抓取时取正文检测；
    # 其余来源在标题/摘要上检测（该条款偶见于摘要），命中即 branch_bid=1 并强制归入信息化
    for it in dedup:
        if not it.get("branch_bid") and detect_branch_bid(
                (it.get("summary") or "") + " " + (it.get("title") or "")):
            it["branch_bid"] = 1
    for it in dedup:
        it["info"] = classify_info(it)
    info_cnt = sum(1 for it in dedup if it["info"])
    branch_cnt = sum(1 for it in dedup if it.get("branch_bid"))
    print(f"  信息化项目 {info_cnt} 条 / 非信息化 {len(dedup) - info_cnt} 条")
    print(f"  允许分公司投标（重点商机） {branch_cnt} 条")

    out = {
        "keyword": KEYWORD,
        "extra_keywords": EXTRA_KEYWORDS,
        "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(dedup), "items": dedup,
    }
    with open(os.path.join(_SCRIPT_DIR, "data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open(os.path.join(_SCRIPT_DIR, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.__BID_DATA__ = " + json.dumps(out, ensure_ascii=False) + ";\n")

    print(f"\n[12/12] 完成：ccgp {len(ccgp)} + ggzy {len(ggzy)} + npjo {len(npjo)} + fjzfcg {len(fjzfcg)} + gct {len(gct)} + xzfw {len(xzfw)} + jogov {len(jogov)} + jogovpz {len(jogovpz)} + fjtzxm {len(fjtzxm)} + joslyy {len(joslyy)} + ccb {len(ccb)} -> 去重后 {len(dedup)} 条")
    print("  写入 data.js / data.json")
    # 预览
    for it in dedup[:8]:
        print(f"  - [{'信息化' if it['info'] else '非信息化'}|{it['business_type']}|{it['notice_type']}] {it['title'][:40]}")
        print(f"      {it['publish_time']} | {it['source']} | {it['url']}")


if __name__ == "__main__":
    main()
