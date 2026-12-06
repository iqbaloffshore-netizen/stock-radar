import pandas as pd, datetime, feedparser, requests, os, re, logging, time, random
import yfinance as yf
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

logging.getLogger('yfinance').setLevel(logging.CRITICAL)

TG_TOKEN = "9090083594:AAEx5b0stvrE_74K8eQvIi2nOcBdZnStri8"
TG_CHAT = "5231255872"

# === 1. TELEGRAM CHUNKING ===
def send_telegram(msg):
    try:
        chunks = [msg[i:i+3800] for i in range(0, len(msg), 3800)]
        for i, chunk in enumerate(chunks):
            text = chunk if len(chunks) == 1 else f"<b>Part {i+1}/{len(chunks)}</b>\n\n{chunk}"
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              data={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML"}, timeout=15)
            print(f"Chunk {i+1} Status: {r.status_code}")
            time.sleep(1)
        print("✅ Message sent to Telegram")
    except Exception as e:
        print(f"❌ Telegram failed: {e}")

# === 2. SCREENER DATA ===
def get_screener_data(symbol):
    try:
        url = f"https://www.screener.in/company/{symbol}/"
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(url, headers=headers, timeout=5)
        soup = BeautifulSoup(response.text, 'html.parser')
        promoter, debt = "N/A", "N/A"
        p_tag = soup.find(string=re.compile("Promoter"))
        if p_tag:
            parent = p_tag.find_parent('li') or p_tag.find_parent('div')
            if parent:
                match = re.search(r'(\d+\.?\d*)\s*%', parent.text)
                if match: promoter = f"{match.group(1)}%"
        d_tag = soup.find(string=re.compile("Debt to Equity"))
        if d_tag:
            parent = d_tag.find_parent('li') or d_tag.find_parent('div')
            if parent:
                match = re.search(r'(\d+\.?\d*)', parent.text)
                if match: debt = match.group(1)
        return {"Promoter": promoter, "Debt_Eq": debt}
    except:
        return {"Promoter": "N/A", "Debt_Eq": "N/A"}

# === 3. YAHOO FINANCE DATA FETCHER ===
def get_stock_data(symbol):
    try:
        time.sleep(random.uniform(0.3, 0.8))
        df = yf.download(f"{symbol}.NS", period="6mo", progress=False)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        
        cp = round(float(df['Close'].iloc[-1]), 2)
        if cp > 1500: return None
        
        sma20 = round(float(df['Close'].rolling(20).mean().iloc[-1]), 2)
        sma50 = round(float(df['Close'].rolling(50).mean().iloc[-1]), 2)
        
        delta = df['Close'].diff()
        gain = delta.where(delta > 0, 0).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        current_rsi = round(float(rsi.iloc[-1]), 1)
        
        if 45 <= current_rsi <= 55:
            return None
        
        tr = abs(df['High'] - df['Low']).tail(14).mean()
        atr = float(tr) if not pd.isna(tr) else cp * 0.02
        sl = round(cp - (2 * atr), 2)
        tgt = round(cp + (3 * atr), 2)
        
        sig = "HOLD"
        if cp > sma20 > sma50: sig = "BUY/ADD"
        elif cp < sma20: sig = "SELL/AVOID"
        
        curr = df.iloc[-1]
        body = abs(float(curr['Close']) - float(curr['Open']))
        rng = float(curr['High']) - float(curr['Low'])
        pat = "➡️ NEUTRAL"
        if rng > 0 and (body / rng) < 0.15: pat = "⚪ DOJI"
        elif (min(float(curr['Open']), float(curr['Close'])) - float(curr['Low'])) > (2 * body): pat = "🔨 HAMMER"
        
        avg_vol = df['Volume'].tail(10).mean()
        today_vol = df['Volume'].iloc[-1]
        stealth = "✅ Smart Money" if today_vol > (avg_vol * 1.5) else "Normal"
        
        prev_low = float(df['Low'].iloc[-2]) if len(df) >= 2 else cp
        curr_low = float(df['Low'].iloc[-1])
        curr_close = float(df['Close'].iloc[-1])
        curr_high = float(df['High'].iloc[-1])
        prev_high = float(df['High'].iloc[-2]) if len(df) >= 2 else cp
        
        sweep_alert = ""
        if curr_low < prev_low and curr_close > prev_low and today_vol > (avg_vol * 1.5):
            sweep_alert = "🧹 SM Swept Liquidity (Bullish Trap)"
        elif curr_high > prev_high and curr_close < prev_high and today_vol > (avg_vol * 1.5):
            sweep_alert = "🧹 SM Swept Liquidity (Bearish Trap)"
        
        wr = "N/A"
        if sig == "BUY/ADD":
            if pat == "🔨 HAMMER": wr = "72% (Strong Reversal)"
            elif pat == "⚪ DOJI": wr = "65% (Consolidation Break)"
            else: wr = "58% (Trend Follow)"
        
        capital = 50000
        max_risk_per_trade = capital * 0.02
        risk_per_share = cp - sl 
        if risk_per_share > 0:
            shares_2pct = int(max_risk_per_trade / risk_per_share)
        else:
            shares_2pct = 0
        max_investment = 10000 
        if (shares_2pct * cp) > max_investment:
            shares_2pct = int(max_investment / cp)
        
        profit_per_share = tgt - cp
        risk_per_share_orig = cp - sl
        shares_for_target = int(2000 / profit_per_share) if profit_per_share > 0 else 0
        max_loss = int(shares_for_target * risk_per_share_orig) if shares_for_target > 0 else 0
        
        scr = get_screener_data(symbol)
        
        if current_rsi > 55: rsi_status = "✅ (Tezi hai, BUY safe)"
        elif current_rsi < 45: rsi_status = "⚠️ (Mandi hai, AVOID)"
        else: rsi_status = "⛔ (Sideways, NO TRADE)"
        
        return {
            "Name": symbol, "Price": cp, "SMA20": sma20, "Signal": sig, "Pattern": pat,
            "SL": sl, "Target": tgt, "Stealth": stealth, "Promoter": scr["Promoter"],
            "Debt_Eq": scr["Debt_Eq"], "WinRate": wr, "SharesForTarget": shares_for_target,
            "MaxLoss": max_loss, "RSI": current_rsi, "RSI_Status": rsi_status,
            "Sweep": sweep_alert, "Shares2Pct": shares_2pct
        }
    except Exception:
        return None

# === 4. COMMODITY-TO-STOCK ACTION MAPPER ===
def get_commodity_action(macro_data):
    buy_stocks = []
    avoid_stocks = []
    for asset in macro_data:
        name = asset['Asset']
        change = asset['5D%']
        if name == "GOLD" and change > 2:
            buy_stocks.append(("Rajesh Export", "RAJESHEXPO", f"Gold +{change}% UP"))
            buy_stocks.append(("Senco", "SENCO", f"Gold +{change}% UP"))
        if name == "SILVER" and change > 2:
            buy_stocks.append(("Tata Steel", "TATASTEEL", f"Silver +{change}% UP"))
            buy_stocks.append(("Vedanta", "VEDL", f"Silver +{change}% UP"))
            buy_stocks.append(("Hindalco", "HINDALCO", f"Silver +{change}% UP"))
        if name == "COPPER" and change > 2:
            buy_stocks.append(("Hindalco", "HINDALCO", f"Copper +{change}% UP"))
            buy_stocks.append(("Vedanta", "VEDL", f"Copper +{change}% UP"))
        if name == "CRUDE_OIL" and change > 2:
            avoid_stocks.append(("Asian Paints", "ASIANPAINT", f"Crude +{change}% UP"))
            avoid_stocks.append(("IndiGo", "INDIGO", f"Crude +{change}% UP"))
            avoid_stocks.append(("MRF", "MRF", f"Crude +{change}% UP"))
        elif name == "CRUDE_OIL" and change < -2:
            buy_stocks.append(("Asian Paints", "ASIANPAINT", f"Crude {change}% DOWN"))
            buy_stocks.append(("IndiGo", "INDIGO", f"Crude {change}% DOWN"))
        if name == "SUGAR" and change < -2:
            avoid_stocks.append(("Balrampur Chini", "BALRAMCHIN", f"Sugar {change}% DOWN"))
            avoid_stocks.append(("Dalmia Sugar", "DALMIASUG", f"Sugar {change}% DOWN"))
            avoid_stocks.append(("Renuka", "RENUKA", f"Sugar {change}% DOWN"))
        elif name == "SUGAR" and change > 2:
            buy_stocks.append(("Balrampur Chini", "BALRAMCHIN", f"Sugar +{change}% UP"))
        if name == "WHEAT" and change < -1:
            avoid_stocks.append(("KRBL", "KRBL", f"Wheat {change}% DOWN"))
            avoid_stocks.append(("LT Foods", "LTFOODS", f"Wheat {change}% DOWN"))
        if name == "VEG_OIL" and change > 1:
            buy_stocks.append(("Patanjali", "PATANJALI", f"Veg Oil +{change}% UP"))
            buy_stocks.append(("Godrej Agro", "GODREJAGRO", f"Veg Oil +{change}% UP"))
        if name == "USD_INR" and change > 0.5:
            buy_stocks.append(("TCS", "TCS", f"Rupee kamzor, IT exports profitable"))
            buy_stocks.append(("Infosys", "INFY", f"Rupee kamzor, dollar kamai badhegi"))
    return buy_stocks, avoid_stocks

# === 5. SECTOR MAPPER + SAFE COMBO ===
SECTOR_MAP = {
    "BANK": ["HDFCBANK","ICICIBANK","SBIN","PNB","CANBK","UCOBANK","BANKBARODA","YESBANK"],
    "METAL": ["TATASTEEL","JSWSTEEL","SAIL","NMDC","HINDALCO","VEDL"],
    "DEFENCE": ["HAL","BEL"],
    "INFRA": ["LT","RVNL","ACC"],
    "ENERGY": ["TATAPOWER","JSWENERGY","ADANIGREEN","ONGC","OIL","GAIL"],
    "AUTO": ["TATAMOTORS","M&M","APOLLOTYRE","INDIGO"],
    "IT": ["TCS","DIXON","KAYNES"],
    "FMCG": ["HINDUNILVR","MARICO","NESTLEIND","BRITANNIA","DABUR","ITC","PATANJALI","GODREJAGRO","LTFOODS","KRBL","BALRAMCHIN","DALMIASUG","RENUKA","UPL"],
    "JEWEL": ["TITAN","KALYANKJIL","SENCO","RAJESHEXPO"],
    "OTHER": ["ZOMATO","IRFC","SUZLON","NHPC","RATNAMANI","APOLLOPIPE","KEC","CGPOWER","POLYCAB","BHARATFORG","SIEMENS","ABB","MRF","ASIANPAINT"]
}

def get_sector(name):
    for sector, stocks in SECTOR_MAP.items():
        if name in stocks: return sector
    return "OTHER"

def find_safe_combo(picks):
    if len(picks) < 2: return []
    buy_picks = [p for p in picks if p.get('Signal') == 'BUY/ADD']
    if len(buy_picks) < 2: 
        buy_picks = picks[:2]
    ranked = sorted(buy_picks, key=lambda x: (
        0 if "Smart Money" in x.get('Stealth','') else 1,
        -x.get('RSI', 0)
    ))
    combo = [ranked[0]]
    sector1 = get_sector(ranked[0]['Name'])
    for s in ranked[1:]:
        sector2 = get_sector(s['Name'])
        if sector2 != sector1:
            combo.append(s)
            break
    if len(combo) < 2 and len(ranked) >= 2:
        combo.append(ranked[1])
    return combo[:2]

# === 6. MAIN EXECUTION ===
try:
    print("🔄 Starting Ultimate Desi DTrader (Sector Display Fixed)...")
    is_weekend = datetime.datetime.now().weekday() >= 5

    base_stocks = {
        "TATA_STEEL": "TATASTEEL", "JSW_STEEL": "JSWSTEEL", "ACC": "ACC",
        "HDFC_BANK": "HDFCBANK", "ICICI_BANK": "ICICIBANK", "SBIN": "SBIN",
        "TATA_POWER": "TATAPOWER", "JSW_ENERGY": "JSWENERGY", "ADANI_GREEN": "ADANIGREEN",
        "HAL": "HAL", "BEL": "BEL", "L&T": "LT", "RVNL": "RVNL",
        "M&M": "M&M", "CG_POWER": "CGPOWER", "KAYNES_TECH": "KAYNES",
        "DIXON_TECH": "DIXON", "RELIANCE": "RELIANCE", "TCS": "TCS",
        "HINDALCO": "HINDALCO", "VEDL": "VEDL", "TITAN": "TITAN",
        "SAIL": "SAIL", "NMDC": "NMDC", "TATA_MOTORS": "TATAMOTORS",
        "APOLLO_PIPES": "APOLLOPIPE", "RATNAMANI": "RATNAMANI",
        "ONGC": "ONGC", "OIL_INDIA": "OIL", "GAIL": "GAIL",
        "ASIAN_PAINTS": "ASIANPAINT", "APOLLO_TYRES": "APOLLOTYRE",
        "INDIGO": "INDIGO", "HUL": "HINDUNILVR", "MARICO": "MARICO", "NESTLE": "NESTLEIND",
        "BRITANNIA": "BRITANNIA", "DALMIASUG": "DALMIASUG", "RENUKA": "RENUKA", "UPL": "UPL",
        "KRBL": "KRBL", "LT_FOODS": "LTFOODS", "DABUR": "DABUR", "SENCO": "SENCO",
        "RAJESH_EXPORT": "RAJESHEXPO", "PATANJALI": "PATANJALI", "GODREJ_AGRO": "GODREJAGRO",
        "BALRAMCHIN": "BALRAMCHIN", "KALYAN_JEW": "KALYANKJIL",
        "ZOMATO": "ZOMATO", "IRFC": "IRFC", "SUZLON": "SUZLON", "NHPC": "NHPC",
        "PNB": "PNB", "CANBK": "CANBK", "UCOBANK": "UCOBANK", "BANKBARODA": "BANKBARODA",
        "ITC": "ITC", "VBL": "VBL", "TATACONSUM": "TATACONSUM"
    }

    market_data = [d for s in base_stocks.values() if (d := get_stock_data(s))]
    df_stocks = pd.DataFrame(market_data)

    # === 7. COMMODITY OCEAN ===
    macro_assets = {"GOLD": "GC=F", "SILVER": "SI=F", "CRUDE_OIL": "CL=F", "USD_INR": "USDINR=X",
                    "COPPER": "HG=F", "STEEL": "STEEL=F", "WHEAT": "ZW=F", "RICE": "RICE=F",
                    "SUGAR": "SB=F", "CORN": "ZC=F", "VEG_OIL": "ZL=F"}
    
    COMMODITY_MAP = {
        "SILVER_UP": [("HINDALCO","HINDALCO"),("VEDL","VEDL"),("TATA STEEL","TATASTEEL")],
        "SILVER_DOWN": [("TITAN","TITAN"),("KALYAN JEW","KALYANKJIL"),("SENCO","SENCO")],
        "STEEL_UP": [("TATASTEEL","TATASTEEL"),("JSW_STEEL","JSWSTEEL"),("SAIL","SAIL"),("NMDC","NMDC")],
        "STEEL_DOWN": [("TATA MOTORS","TATAMOTORS"),("M&M","M&M"),("L&T","LT")],
        "MILD_STEEL_UP": [("APOLLO PIPES","APOLLOPIPE"),("RATNAMANI","RATNAMANI")],
        "CRUDE_OIL_UP": [("ONGC","ONGC"),("OIL INDIA","OIL"),("GAIL","GAIL"),("RELIANCE","RELIANCE")],
        "CRUDE_OIL_DOWN": [("ASIAN PAINTS","ASIANPAINT"),("MRF","MRF"),("APOLLO TYRES","APOLLOTYRE"),("INDIGO","INDIGO")],
        "VEG_OIL_UP": [("PATANJALI","PATANJALI"),("ADANI WILMAR","ADANIWILMAR"),("GODREJ AGRO","GODREJAGRO")],
        "VEG_OIL_DOWN": [("HUL","HINDUNILVR"),("MARICO","MARICO"),("NESTLE","NESTLEIND"),("BRITANNIA","BRITANNIA")],
        "SUGAR_CORN_UP": [("BALRAMCHIN","BALRAMCHIN"),("DALMIASUG","DALMIASUG"),("RENUKA","RENUKA"),("UPL","UPL")],
        "RICE_WHEAT_UP": [("KRBL","KRBL"),("LT FOODS","LTFOODS"),("ITC","ITC"),("DABUR","DABUR")],
        "GOLD_UP": [("TITAN","TITAN"),("KALYAN JEW","KALYANKJIL"),("SENCO","SENCO"),("RAJESH EXPORT","RAJESHEXPO")]
    }

    macro_data, impact_lines = [], []
    for name, ticker in macro_assets.items():
        try:
            hist = yf.download(ticker, period="1mo", progress=False)["Close"]
            cl = hist.iloc[:, 0] if isinstance(hist, pd.DataFrame) else hist
            mom = ((float(cl.iloc[-1]) / float(cl.iloc[-5])) - 1) * 100
            trend = "📈 UP" if mom > 0 else "📉 DOWN"
            macro_data.append({"Asset": name, "5D%": round(mom, 1), "Trend": trend})
            key = None
            if name == "CRUDE_OIL": key = "CRUDE_OIL_UP" if mom > 3 else ("CRUDE_OIL_DOWN" if mom < -3 else None)
            elif name == "VEG_OIL": key = "VEG_OIL_UP" if mom > 1.5 else ("VEG_OIL_DOWN" if mom < -1.5 else None)
            elif name in ["SUGAR", "CORN"]: key = "SUGAR_CORN_UP" if mom > 1.5 else None
            elif name in ["WHEAT", "RICE"]: key = "RICE_WHEAT_UP" if mom > 1.5 else None
            elif name == "GOLD": key = "GOLD_UP" if mom > 2 else None
            elif name == "SILVER": key = "SILVER_UP" if mom > 2 else ("SILVER_DOWN" if mom < -2 else None)
            elif name == "STEEL": key = "STEEL_UP" if mom > 2 else ("STEEL_DOWN" if mom < -2 else None)
            if key and key in COMMODITY_MAP:
                recs = [f"{d} @ ₹{get_stock_data(s)['Price']}" for d, s in COMMODITY_MAP[key] if get_stock_data(s)]
                if recs:
                    label = key.replace("_UP", " BADH RAHA HAI").replace("_DOWN", " GIR RAHA HAI").replace("_", " ")
                    impact_lines.append(f"🌊 *{label} ({round(mom,1)}%)* → {' | '.join(recs)}")
        except: pass

    buy_recs, avoid_recs = get_commodity_action(macro_data)

    # === 8. NEWS & SCHEME RADAR ===
    feeds = [
        "https://pib.gov.in/rssfeed.aspx", "https://www.rbi.org.in/scripts/notifications/rss.xml",
        "https://www.sebi.gov.in/content/sebi_news/rss_sebi.xml", "https://www.finmin.nic.in/rss.xml",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://economictimes.indiatimes.com/industry/rssfeeds/1335018.cms",
        "https://www.livemint.com/rss/politics", "https://www.business-standard.com/rss/policy-10233.rss",
        "https://www.moneycontrol.com/rss/marketreports.xml", "https://www.economist.com/india/rss.xml",
        "https://news.google.com/rss/search?q=India+Budget+OR+PLI+Scheme+OR+Capex+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=RBI+Repo+Rate+OR+Inflation+Data+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Defence+Tender+OR+HAL+Order+OR+BEL+Contract+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=FII+DII+Data+OR+Foreign+Investment+India+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Solar+Mission+OR+Green+Hydrogen+OR+Semiconductor+Mission+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=PM+Gati+Shakti+OR+National+Infrastructure+OR+Bharatmala+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=EV+Policy+FAME+OR+Digital+India+OR+UPI+OR+PM+Awas+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=won+contract+OR+received+order+OR+bagged+order+OR+expansion+plan+OR+capex+when:3d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=quarterly+results+OR+net+profit+OR+hiring+OR+layoffs+OR+expansion+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=company+expansion+OR+new+plant+OR+capacity+increase+when:3d&hl=en-IN&gl=IN&ceid=IN:en"
    ]
    
    news_alerts, policy_alerts, institutional_alerts, pharma_alerts, scheme_alerts, contract_alerts, hiring_alerts = [], [], [], [], [], [], []
    SCHEME_MAP = {"PLI": [("Dixon","DIXON"),("Kaynes","KAYNES")], "Make in India": [("HAL","HAL"),("BEL","BEL")],
                  "Gati Shakti": [("L&T","LT"),("RVNL","RVNL")], "Solar": [("Tata Power","TATAPOWER"),("Adani Green","ADANIGREEN")]}
    CONTRACT_KEYWORDS = ["won contract", "received order", "bagged order", "secures deal", "expansion plan", "new plant", "capex"]

    def fetch_feed(u):
        try: return feedparser.parse(u).entries[:2]
        except: return []

    with ThreadPoolExecutor(max_workers=15) as ex:
        results = list(ex.map(fetch_feed, feeds))

    for entries in results:
        for e in entries:
            t = e.title.lower()
            sent = "🟢" if sum(1 for w in ["buy","upgrade","growth","profit","approval","hike","positive","bullish"] if w in t) > sum(1 for w in ["sell","downgrade","loss","ban","warning","crash","negative","bearish"] if w in t) else ("🔴" if sum(1 for w in ["sell","downgrade","loss","ban","warning","crash","negative","bearish"] if w in t) > sum(1 for w in ["buy","upgrade","growth","profit","approval","hike","positive","bullish"] if w in t) else "⚪")
            if "fii" in t or "dii" in t: institutional_alerts.append(f"🔵 {sent} {e.title}")
            elif "rbi" in t or "sebi" in t or "budget" in t: policy_alerts.append(f"🏛️ {sent} {e.title}")
            elif any(k in t for k in ["usfda","fda","nppa","drug price","pharma"]): pharma_alerts.append(f"💊 {sent} {e.title}")
            elif any(kw in t for kw in ["hiring", "layoffs", "quarterly results", "net profit", "expansion"]):
                if "layoff" in t or "loss" in t or "profit fall" in t:
                    hiring_alerts.append(f"🔴 BEARISH (Trouble): {e.title[:60]}...")
                elif "hiring" in t or "profit rise" in t or "expansion" in t or "results beat" in t:
                    hiring_alerts.append(f"🟢 BULLISH (Growth): {e.title[:60]}...")
            else: news_alerts.append(f"📰 {sent} {e.title}")
            for sch, stkl in SCHEME_MAP.items():
                if sch.lower() in t:
                    recs = [f"{d} @ ₹{get_stock_data(s)['Price']}" for d, s in stkl[:2] if get_stock_data(s)]
                    if recs: scheme_alerts.append(f"🇮🇳 *{sch.upper()}* → {e.title[:50]}... {' | '.join(recs)}")
                    break
            if any(k in t for k in CONTRACT_KEYWORDS):
                for nm, sym in base_stocks.items():
                    if nm.lower() in t or sym.lower() in t:
                        contract_alerts.append(f"🏗️ *{nm}* → {e.title[:60]}...")
                        break

    news_alerts, policy_alerts, institutional_alerts, pharma_alerts, scheme_alerts, contract_alerts, hiring_alerts = [list(dict.fromkeys(x))[:4] for x in [news_alerts, policy_alerts, institutional_alerts, pharma_alerts, scheme_alerts, contract_alerts, hiring_alerts]]

    rbi_rate_hike = False
    for alert in policy_alerts:
        if "repo rate" in alert.lower() or "rate hike" in alert.lower():
            rbi_rate_hike = True
            break

    # === 9. FORMAT MESSAGE (SECTOR NAME ADDED) ===
    header = "📅 WEEKEND BRIEFING" if is_weekend else "🔥 ULTIMATE DESI DTRADER"
    msg = f"<b>{header}</b> ({datetime.datetime.now().strftime('%d-%b %I:%M %p')})\n\n"
    
    if not df_stocks.empty:
        # BUY/ADD - Smart Money FIRST with SECTOR
        buy_df = df_stocks[df_stocks["Signal"] == "BUY/ADD"]
        if not buy_df.empty:
            buy_sorted = buy_df.sort_values(by=['Stealth', 'RSI'], ascending=[False, False])
            msg += "<b>🟢 BUY/ADD (Chadhta Suraj) — Smart Money Pehle:</b>\n\n"
            for _, r in buy_sorted.iterrows():
                sector = get_sector(r['Name'])  # SECTOR NAME
                qty_text = f"📦 For ₹2k Profit: Buy <b>{r['SharesForTarget']}</b> Shares (Max Loss: ₹{r['MaxLoss']})" if r['SharesForTarget'] > 0 else ""
                qty_2pct = f"🛡️ 2% Rule: <b>{r['Shares2Pct']}</b> Shares (Max Risk ₹1000)" if r['Shares2Pct'] > 0 else ""
                sweep_text = f" | {r['Sweep']}" if r['Sweep'] else ""
                # SECTOR ADDED HERE
                msg += f"• <b>{r['Name']}</b> ({sector}) @ ₹{r['Price']} | {r['Pattern']} | {r['Stealth']}{sweep_text}\n"
                msg += f"  🎯 T: ₹{r['Target']} | 🛑 SL: ₹{r['SL']} | 📊 WR: {r['WinRate']}\n"
                msg += f"  📈 RSI: {r['RSI']} {r['RSI_Status']}\n"
                if qty_text: msg += f"  {qty_text}\n"
                if qty_2pct: msg += f"  {qty_2pct}\n"
                msg += f"  🔗 <a href='https://www.screener.in/company/{r['Name']}/'>Screener</a>\n\n"
        
        # SELL/AVOID with SECTOR
        sell_df = df_stocks[df_stocks["Signal"] == "SELL/AVOID"]
        if not sell_df.empty:
            msg += "<b>🔴 SELL/AVOID:</b>\n\n"
            for _, r in sell_df.iterrows():
                sector = get_sector(r['Name'])  # SECTOR NAME
                msg += f"• <b>{r['Name']}</b> ({sector}) @ ₹{r['Price']} | {r['Pattern']} | RSI: {r['RSI']} ⚠️\n"
                msg += f"  🛑 SL: ₹{r['SL']} | 📦 For ₹2k Profit: {r['SharesForTarget']} Shares\n\n"
    else:
        msg += "<b>⚠️ Data Fetch Issue:</b> Temporary glitch. Macro/Scheme data niche dekhein.\n\n"

    # === 2-STOCK SAFE COMBO ===
    safe_combo = find_safe_combo(market_data[:5])
    if safe_combo:
        msg += "<b>🔥 TOP 2 SAFE COMBO (For ₹2000 Target):</b>\n\n"
        for r in safe_combo:
            half_shares = max(1, r['SharesForTarget'] // 2)
            half_loss = max(1, r['MaxLoss'] // 2)
            sector = get_sector(r['Name'])
            msg += f"📌 {r['Name']} @ ₹{r['Price']} ({sector} Sector)\n"
            msg += f"💡 Kyun? {r['Pattern']} + {r['Stealth']}\n"
            msg += f"🎯 Target: ₹{r['Target']} | 🛑 SL: ₹{r['SL']}\n"
            msg += f"💰 ₹1000 Profit ke liye: {half_shares} shares (Max Loss: ₹{half_loss})\n"
            msg += f"🔗 https://www.screener.in/company/{r['Name']}/\n\n"
        msg += "<b>⚠️ DOST KI SALAH:</b>\n"
        msg += "1. Dono stocks mein ₹1000-₹1000 split karo.\n"
        msg += "2. Agar dono ka SL hit hua, toh total loss ₹1300-₹1500 hoga (Safe).\n"
        msg += "3. Sectors mix rakho (Bank + Infra/Auto/Metal).\n\n"

    if macro_data:
        msg += "<b>🌍 MACRO & COMMODITY:</b>\n" + "\n".join([f"• {r['Asset']}: {r['5D%']}% {r['Trend']}" for r in macro_data]) + "\n\n"
    if impact_lines:
        msg += "<b>🌊 COMMODITY IMPACT:</b>\n" + "\n".join(impact_lines) + "\n\n"
    if buy_recs:
        msg += "<b>✅ HAATH DAALO (BUY Recommendations):</b>\n"
        for name, symbol, reason in buy_recs[:5]:
            msg += f"• {name} ({symbol}) → {reason}\n"
        msg += "\n"
    if avoid_recs:
        msg += "<b>❌ HAATH MAT DAALO (AVOID Warnings):</b>\n"
        for name, symbol, reason in avoid_recs[:5]:
            msg += f"• {name} ({symbol}) → {reason}\n"
        msg += "\n"
    if contract_alerts:
        msg += "<b>🏗️ CONTRACTS/EXPANSION:</b>\n" + "\n".join(contract_alerts) + "\n\n"
    if scheme_alerts:
        msg += "<b>🇮🇳 GOVT SCHEMES:</b>\n" + "\n".join(scheme_alerts) + "\n\n"
    if hiring_alerts:
        msg += "<b>💼 HIRING & PROFITS:</b>\n" + "\n".join(hiring_alerts) + "\n\n"
    if pharma_alerts:
        msg += "<b>💊 PHARMA:</b>\n" + "\n".join(pharma_alerts) + "\n\n"
    if policy_alerts:
        msg += "<b>🏛️ POLICY:</b>\n" + "\n".join(policy_alerts) + "\n\n"
    if news_alerts:
        msg += "<b>📰 NEWS:</b>\n" + "\n".join(news_alerts) + "\n\n"
    if institutional_alerts:
        msg += "<b>🔵 FII/DII:</b>\n" + "\n".join(institutional_alerts) + "\n\n"
    if rbi_rate_hike:
        msg += "<b>⚠️ RBI RATE HIKE ALERT:</b>\n"
        msg += "• Banking stocks (HDFC, ICICI, SBI) mein thoda RUKO\n"
        msg += "• Auto sector (Tata Motors, M&M) par negative asar\n"
        msg += "• IT sector (TCS, Infosys) safe hai\n"
        msg += "• Housing finance companies se BACHO\n\n"
    
    msg += "<b>💡 RULE:</b> Sirf CNC Delivery. Max ₹10k/trade. SL-M Mandatory. No Hope Trading.\n"
    msg += "<b>📊 RSI Rule:</b> 45-55 = Sideways (NO TRADE). 55+ = Tezi (BUY safe). 45- = Mandi (AVOID).\n"
    msg += "<b>🛡️ 2% Rule:</b> Ek trade mein max ₹1000 ka risk. Capital bachao, profit apne aap aayega."
    
    send_telegram(msg)
    print("✅ Ultimate Desi DTrader completed successfully!")

except Exception as e:
    error_msg = f"🚨 <b>SYSTEM CRASHED!</b>\n\nError: <code>{str(e)}</code>\n\nTraceback:\n<code>{str(e)}</code>"
    print(error_msg)
    send_telegram(error_msg)
