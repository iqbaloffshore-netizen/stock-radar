import pandas as pd, datetime, feedparser, requests, logging, time, random
import yfinance as yf
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

logging.getLogger('yfinance').setLevel(logging.CRITICAL)

TG_TOKEN = "9090083594:AAEx5b0stvrE_74K8eQvIi2nOcBdZnStri8"
TG_CHAT = "5231255872"
CAPITAL = 50000
TARGET_PROFIT = 2000

# === 1. TELEGRAM SENDER (Plain Text + Chunking, No HTML Bugs) ===
def send_telegram(msg):
    try:
        chunks = [msg[i:i+3800] for i in range(0, len(msg), 3800)]
        for i, chunk in enumerate(chunks):
            text = chunk if len(chunks) == 1 else f"Part {i+1}/{len(chunks)}\n\n{chunk}"
            requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          data={"chat_id": TG_CHAT, "text": text}, timeout=15)
            time.sleep(1)
        print("✅ Message sent to Telegram")
    except Exception as e:
        print(f"❌ Telegram failed: {e}")

def get_sentiment(title):
    t = title.lower()
    pos = ["buy","upgrade","growth","profit","approval","hike","positive","bullish","surge","gain","won","secured","beat"]
    neg = ["sell","downgrade","loss","ban","warning","crash","negative","bearish","fraud","scam","fall","probe","layoff"]
    score = sum(1 for w in pos if w in t) - sum(1 for w in neg if w in t)
    return "🟢" if score > 0 else ("🔴" if score < 0 else "⚪")

# === 2. SCREENER SCRAPER (Promoter + Debt = Fraud Check) ===
def get_screener_data(symbol):
    try:
        url = f"https://www.screener.in/company/{symbol}/"
        headers = {"User-Agent": "Mozilla/5.0"}
        soup = BeautifulSoup(requests.get(url, headers=headers, timeout=5).text, 'html.parser')
        promoter, debt = "N/A", "N/A"
        p_tag = soup.find(string=re.compile("Promoter")) if False else None
        import re as _re
        p_tag = soup.find(string=_re.compile("Promoter"))
        if p_tag:
            parent = p_tag.find_parent('li') or p_tag.find_parent('div')
            if parent:
                m = _re.search(r'(\d+\.?\d*)\s*%', parent.text)
                if m: promoter = f"{m.group(1)}%"
        d_tag = soup.find(string=_re.compile("Debt to Equity"))
        if d_tag:
            parent = d_tag.find_parent('li') or d_tag.find_parent('div')
            if parent:
                m = _re.search(r'(\d+\.?\d*)', parent.text)
                if m: debt = float(m.group(1))
        return {"Promoter": promoter, "Debt_Eq": debt}
    except:
        return {"Promoter": "N/A", "Debt_Eq": "N/A"}

# === 3. AFFORDABLE POOL (Under ₹1500, High Liquidity) ===
AFFORDABLE_POOL = [
    "ZOMATO","IRFC","SUZLON","NHPC","TATAPOWER","YESBANK","PNB","BANKBARODA",
    "CANBK","UCOBANK","ITC","TATAMOTORS","UPL","RENUKA","KRBL","DALMIASUG",
    "GAIL","ONGC","OIL","RATNAMANI","APOLLOPIPE","KEC","BALRAMCHIN","SENCO",
    "RAJESHEXPO","KALYANKJIL","MARICO","PATANJALI","VBL","TATACONSUM","DIXON",
    "KAYNES","CGPOWER","RVNL","BEL","M&M","SBIN","ICICIBANK","HDFCBANK","ACC",
    "JSWSTEEL","TATASTEEL","VEDL","HINDALCO","SAIL","NMDC","GODREJAGRO","LTFOODS",
    "HAL","LT","TCS","RELIANCE","HINDUNILVR","ASIANPAINT","APOLLOTYRE","INDIGO",
    "NESTLEIND","BRITANNIA","DABUR","BHARATFORG","SIEMENS","ABB","POLYCAB"
]

# === 4. STOCK DATA (Yahoo Bypass + RSI + Sweep + 2% Rule) ===
def get_stock_data(symbol):
    try:
        time.sleep(random.uniform(0.3, 0.8))
        df = yf.download(f"{symbol}.NS", period="6mo", progress=False)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)

        cp = round(float(df['Close'].iloc[-1]), 2)
        if cp > 1500: return None  # Budget Filter

        sma20 = round(float(df['Close'].rolling(20).mean().iloc[-1]), 2)
        sma50 = round(float(df['Close'].rolling(50).mean().iloc[-1]), 2)

        # RSI 14
        delta = df['Close'].diff()
        gain = delta.where(delta > 0, 0).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = round(float((100 - (100 / (1 + rs))).iloc[-1]), 1)
        if 45 <= rsi <= 55: return None  # Sideways NO-TRADE Zone

        tr = abs(df['High'] - df['Low']).tail(14).mean()
        atr = float(tr) if not pd.isna(tr) else cp * 0.02
        sl = round(cp - (2 * atr), 2)
        tgt = round(cp + (3 * atr), 2)

        sig = "HOLD"
        if cp > sma20 > sma50: sig = "BUY"
        elif cp < sma20: sig = "AVOID"

        curr = df.iloc[-1]
        body = abs(float(curr['Close']) - float(curr['Open']))
        rng = float(curr['High']) - float(curr['Low'])
        pat = "Normal"
        if rng > 0 and (body / rng) < 0.15: pat = "Doji (Confusion)"
        elif (min(float(curr['Open']), float(curr['Close'])) - float(curr['Low'])) > (2 * body): pat = "Hammer (Reversal)"

        avg_vol = df['Volume'].tail(10).mean()
        today_vol = df['Volume'].iloc[-1]
        stealth = "Smart Money (Vol 1.5x+)" if today_vol > (avg_vol * 1.5) else "Normal activity"

        # Liquid Sweep Detector (SMC)
        sweep = ""
        prev_low = float(df['Low'].iloc[-2])
        curr_low = float(df['Low'].iloc[-1])
        curr_close = float(df['Close'].iloc[-1])
        if curr_low < prev_low and curr_close > prev_low and today_vol > (avg_vol * 2):
            sweep = "🧹 Bullish Sweep (Stop Hunt)"

        if sig != "BUY" and pat == "Normal" and not sweep: return None

        # 2% Rule + ₹2000 Target Position Sizing
        max_risk = CAPITAL * 0.02  # ₹1000
        risk_per_share = cp - sl
        shares_2pct = int(max_risk / risk_per_share) if risk_per_share > 0 else 0
        if shares_2pct * cp > 10000: shares_2pct = int(10000 / cp)  # Max ₹10k/trade
        profit_per_share = tgt - cp
        shares_for_target = int(TARGET_PROFIT / profit_per_share) if profit_per_share > 0 else 0
        max_loss = int(shares_for_target * risk_per_share) if shares_for_target > 0 else 0

        scr = get_screener_data(symbol)
        fraud = isinstance(scr['Debt_Eq'], float) and scr['Debt_Eq'] > 1.5

        return {
            "Name": symbol, "Price": cp, "RSI": rsi, "Pattern": pat, "Stealth": stealth,
            "Sweep": sweep, "SL": sl, "Target": tgt, "Shares": shares_for_target,
            "Shares2Pct": shares_2pct, "MaxLoss": max_loss, "Signal": sig,
            "Fraud": fraud, "Promoter": scr["Promoter"]
        }
    except:
        return None

# === 5. MAIN ===
try:
    print("🔄 Starting Iqbal Pro Master Radar...")
    is_weekend = datetime.datetime.now().weekday() >= 5

    # News feeds (20+ sources, URLs FIXED)
    feeds = [
        "https://pib.gov.in/rssfeed.aspx",
        "https://www.rbi.org.in/scripts/notifications/rss.xml",
        "https://www.sebi.gov.in/content/sebi_news/rss_sebi.xml",
        "https://www.finmin.nic.in/rss.xml",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://economictimes.indiatimes.com/industry/rssfeeds/1335018.cms",
        "https://www.livemint.com/rss/politics",
        "https://www.business-standard.com/rss/policy-10233.rss",
        "https://www.moneycontrol.com/rss/marketreports.xml",
        "https://www.economist.com/india/rss.xml",
        "https://news.google.com/rss/search?q=India+Budget+OR+PLI+Scheme+OR+Capex+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=RBI+Repo+Rate+OR+Inflation+Data+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Defence+Tender+OR+HAL+Order+OR+BEL+Contract+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=FII+DII+Data+OR+Foreign+Investment+India+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Solar+Mission+OR+Green+Hydrogen+OR+Semiconductor+Mission+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=PM+Gati+Shakti+OR+National+Infrastructure+OR+Bharatmala+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=EV+Policy+FAME+OR+Digital+India+OR+UPI+OR+PM+Awas+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=won+contract+OR+received+order+OR+bagged+order+OR+expansion+plan+OR+capex+when:3d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=quarterly+results+OR+net+profit+OR+hiring+OR+layoffs+OR+expansion+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Adani+OR+BJP+OR+Election+OR+Modi+when:1d&hl=en-IN&gl=IN&ceid=IN:en"
    ]

    SCHEME_MAP = {
        "PLI": ["DIXON", "KAYNES", "M&M"],
        "Make in India": ["HAL", "BEL", "RVNL"],
        "Gati Shakti": ["LT", "RVNL", "ACC"],
        "Solar": ["TATAPOWER", "ADANIGREEN"],
        "PM Awas": ["ACC", "POLYCAB"],
        "FAME": ["TATAMOTORS", "M&M"]
    }
    CONTRACT_KEYWORDS = ["won contract", "received order", "bagged order", "secures deal", "expansion plan", "new plant", "capex"]
    HIRING_KEYWORDS = ["hiring", "layoffs", "quarterly results", "net profit", "expansion", "results beat"]
    ADANI_KEYWORDS = ["adani", "bjp", "election", "modi", "sarkar"]

    all_news, scheme_alerts, contract_alerts, hiring_alerts, pharma_alerts, adani_alerts, news_alerts = [], [], [], [], [], [], []

    def fetch_feed(u):
        try: return feedparser.parse(u).entries[:2]
        except: return []

    with ThreadPoolExecutor(max_workers=15) as ex:
        results = list(ex.map(fetch_feed, feeds))

    for entries in results:
        for e in entries:
            t = e.title.lower()
            all_news.append(e.title)
            sent = get_sentiment(e.title)
            for sch, stkl in SCHEME_MAP.items():
                if sch.lower() in t:
                    scheme_alerts.append(f"🇮🇳 {sch.upper()}: {e.title[:55]}... → {', '.join(stkl[:3])}")
                    break
            if any(k in t for k in CONTRACT_KEYWORDS):
                contract_alerts.append(f"🏗️ {sent} {e.title[:60]}")
            if any(k in t for k in HIRING_KEYWORDS):
                tag = "🟢 GROWTH" if any(k in t for k in ["hiring","profit rise","expansion","beat"]) else "🔴 TROUBLE"
                hiring_alerts.append(f"💼 {tag}: {e.title[:60]}")
            if any(k in t for k in ["usfda","fda","nppa","drug price","pharma"]):
                pharma_alerts.append(f"💊 {sent} {e.title[:60]}")
            if any(k in t for k in ADANI_KEYWORDS):
                adani_alerts.append(f"🔴 {e.title[:60]}")
            if not scheme_alerts or scheme_alerts[-1] not in e.title:
                news_alerts.append(f"📰 {sent} {e.title[:60]}")

    scheme_alerts = list(dict.fromkeys(scheme_alerts))[:3]
    contract_alerts = list(dict.fromkeys(contract_alerts))[:3]
    hiring_alerts = list(dict.fromkeys(hiring_alerts))[:3]
    pharma_alerts = list(dict.fromkeys(pharma_alerts))[:3]
    adani_alerts = list(dict.fromkeys(adani_alerts))[:3]
    news_alerts = list(dict.fromkeys(news_alerts))[:4]

    # Stocks
    market_data = [d for s in AFFORDABLE_POOL if (d := get_stock_data(s))]
    market_data.sort(key=lambda x: x['Price'])
    top_picks = market_data[:5]

    header = "📅 WEEKEND BRIEFING" if is_weekend else "🔥 ULTIMATE DESI DTRADER"
    msg = f"{header} ({datetime.datetime.now().strftime('%d-%b %I:%M %p')})\n\n"

    if top_picks:
        msg += "🟢 BUY/ADD (Chadhta Suraj):\n\n"
        for r in top_picks:
            reasons = []
            if "Smart Money" in r['Stealth']: reasons.append("Bade players aa rahe")
            if "Hammer" in r['Pattern']: reasons.append("Gira tha, ab uthne wala")
            if r['Sweep']: reasons.append(r['Sweep'])
            for n in all_news:
                if r['Name'].lower() in n.lower():
                    reasons.append(f"News: {n[:35]}"); break
            reason = " | ".join(reasons) if reasons else "Uptrend + Volume"
            fraud = " ⚠️ HIGH DEBT" if r['Fraud'] else ""
            msg += f"• {r['Name']} @ ₹{r['Price']}{fraud}\n"
            msg += f"  💡 KYUN: {reason}\n"
            msg += f"  📊 RSI: {r['RSI']} | 🎯 T: ₹{r['Target']} | 🛑 SL: ₹{r['SL']}\n"
            msg += f"  💰 ₹2k Profit: {r['Shares']} shares (Max Loss ₹{r['MaxLoss']})\n"
            msg += f"  🛡️ 2% Rule: {r['Shares2Pct']} shares (Max Risk ₹1000)\n"
            msg += f"  🔗 https://www.screener.in/company/{r['Name']}/\n\n"
    else:
        msg += "⚠️ Aaj koi strong sasta mauka nahi mila. Cash bacha kar rakho.\n\n"

    # Commodities
    macro_assets = {"GOLD":"GC=F","SILVER":"SI=F","CRUDE_OIL":"CL=F","USD_INR":"USDINR=X",
                    "STEEL":"STEEL=F","WHEAT":"ZW=F","SUGAR":"SB=F","CORN":"ZC=F","VEG_OIL":"ZL=F"}
    COMMODITY_MAP = {
        "SILVER_UP": "HINDALCO, VEDL, TATASTEEL", "SILVER_DOWN": "TITAN, KALYANKJIL, SENCO",
        "STEEL_UP": "TATASTEEL, JSWSTEEL, SAIL, NMDC", "STEEL_DOWN": "TATAMOTORS, M&M, LT",
        "CRUDE_OIL_UP": "ONGC, OIL, GAIL", "CRUDE_OIL_DOWN": "ASIANPAINT, APOLLOTYRE, INDIGO",
        "VEG_OIL_UP": "PATANJALI, GODREJAGRO", "SUGAR_CORN_UP": "BALRAMCHIN, DALMIASUG, RENUKA, UPL",
        "RICE_WHEAT_UP": "KRBL, LTFOODS, ITC, DABUR", "GOLD_UP": "TITAN, KALYANKJIL, SENCO, RAJESHEXPO"
    }
    macro_msg, impact_lines = "", []
    for name, ticker in macro_assets.items():
        try:
            hist = yf.download(ticker, period="1mo", progress=False)["Close"]
            cl = hist.iloc[:, 0] if isinstance(hist, pd.DataFrame) else hist
            mom = ((float(cl.iloc[-1]) / float(cl.iloc[-5])) - 1) * 100
            macro_msg += f"• {name}: {round(mom,1)}% {'📈 UP' if mom > 0 else '📉 DOWN'}\n"
            key = None
            if name == "CRUDE_OIL": key = "CRUDE_OIL_UP" if mom > 3 else ("CRUDE_OIL_DOWN" if mom < -3 else None)
            elif name == "VEG_OIL": key = "VEG_OIL_UP" if mom > 1.5 else None
            elif name in ["SUGAR","CORN"]: key = "SUGAR_CORN_UP" if mom > 1.5 else None
            elif name in ["WHEAT"]: key = "RICE_WHEAT_UP" if mom > 1.5 else None
            elif name == "GOLD": key = "GOLD_UP" if mom > 2 else None
            elif name == "SILVER": key = "SILVER_UP" if mom > 2 else ("SILVER_DOWN" if mom < -2 else None)
            elif name == "STEEL": key = "STEEL_UP" if mom > 2 else ("STEEL_DOWN" if mom < -2 else None)
            if key and key in COMMODITY_MAP:
                lbl = key.replace("_UP"," BADH RAHA HAI").replace("_DOWN"," GIR RAHA HAI").replace("_"," ")
                impact_lines.append(f"🌊 {lbl} ({round(mom,1)}%) → {COMMODITY_MAP[key]}")
        except: pass
    if macro_msg: msg += "🌍 MACRO & COMMODITY:\n" + macro_msg + "\n"
    if impact_lines: msg += "🌊 COMMODITY IMPACT:\n" + "\n".join(impact_lines) + "\n\n"

    if contract_alerts: msg += "🏗️ CONTRACTS/EXPANSION:\n" + "\n".join(contract_alerts) + "\n\n"
    if hiring_alerts: msg += "💼 HIRING & PROFITS:\n" + "\n".join(hiring_alerts) + "\n\n"
    if scheme_alerts: msg += "🇮🇳 GOVT SCHEMES:\n" + "\n".join(scheme_alerts) + "\n\n"
    if pharma_alerts: msg += "💊 PHARMA:\n" + "\n".join(pharma_alerts) + "\n\n"
    if adani_alerts: msg += "🔴 ADANI/POLITICAL RISK:\n" + "\n".join(adani_alerts) + "\n\n⚠️ Election time Adani se door raho.\n\n"
    if news_alerts: msg += "📰 NEWS:\n" + "\n".join(news_alerts) + "\n\n"

    msg += "💡 RULE: Sirf CNC Delivery. Max ₹10k/trade. SL-M Mandatory. No Hope Trading."
    send_telegram(msg)
    print("✅ Jail-Cancel Blueprint Executed!")

except Exception as e:
    send_telegram(f"🚨 SYSTEM CRASHED!\nError: {str(e)}")
    print(f"🚨 {e}")
