import pandas as pd, datetime, feedparser, requests, os, re, logging, time, random
import yfinance as yf
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

logging.getLogger('yfinance').setLevel(logging.CRITICAL)

TG_TOKEN = "9090083594:AAEx5b0stvrE_74K8eQvIi2nOcBdZnStri8"
TG_CHAT = "5231255872"

# === 1. TELEGRAM SENDER (Clean Text + Chunking, No HTML Bugs) ===
def send_telegram(msg):
    try:
        chunks = [msg[i:i+3800] for i in range(0, len(msg), 3800)]
        for i, chunk in enumerate(chunks):
            text = chunk if len(chunks) == 1 else f"Part {i+1}/{len(chunks)}\n\n{chunk}"
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", 
                              data={"chat_id": TG_CHAT, "text": text}, timeout=15)
            print(f"Chunk {i+1} Status: {r.status_code}")
            time.sleep(1)
        print("✅ Message sent to Telegram")
    except Exception as e:
        print(f"❌ Telegram failed: {e}")

def get_sentiment(title):
    pos = ["buy", "upgrade", "growth", "profit", "approval", "hike", "positive", "bullish", "surge", "gain", "won", "secured", "raises", "beat"]
    neg = ["sell", "downgrade", "loss", "ban", "warning", "crash", "negative", "bearish", "fraud", "scam", "fall", "probe", "cut", "slump"]
    t = title.lower()
    score = sum(1 for w in pos if w in t) - sum(1 for w in neg if w in t)
    return "🟢" if score > 0 else ("🔴" if score < 0 else "⚪")

# === 2. NEWS TO STOCK MAPPER (Connect the Dots Logic) ===
NEWS_STOCK_MAP = {
    "rbi": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "repo": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "inflation": ["HDFCBANK", "ICICIBANK", "SBIN", "ITC"],
    "pli": ["DIXON", "KAYNES", "TATAPOWER"],
    "solar": ["TATAPOWER", "ADANIGREEN", "DIXON"],
    "defence": ["HAL", "BEL"],
    "order": ["HAL", "BEL", "LT", "RVNL"],
    "tender": ["HAL", "BEL", "LT", "RVNL"],
    "gati shakti": ["LT", "RVNL", "ACC"],
    "infra": ["LT", "RVNL", "ACC", "TATASTEEL"],
    "rail": ["RVNL", "LT"],
    "fii": ["RELIANCE", "HDFCBANK", "ICICIBANK", "TCS"],
    "dii": ["RELIANCE", "HDFCBANK", "ICICIBANK", "TCS"],
    "bank": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "auto": ["TATAMOTORS", "M&M"],
    "ev": ["TATAMOTORS", "M&M", "TATAPOWER"],
    "oil": ["ONGC", "OIL", "GAIL", "RELIANCE"],
    "crude": ["ONGC", "OIL", "GAIL", "RELIANCE", "ASIANPAINT", "MRF"],
    "ai": ["TCS", "INFY"],
    "tech": ["TCS", "INFY"],
    "steel": ["TATASTEEL", "JSWSTEEL", "SAIL"],
    "metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL"]
}

# === 3. COMMODITY OCEAN MAP (12 Commodities) ===
COMMODITY_MAP = {
    "SILVER_UP": ["HINDALCO", "VEDL", "TATASTEEL"],
    "SILVER_DOWN": ["TITAN", "KALYANKJIL", "SENCO"],
    "STEEL_UP": ["TATASTEEL", "JSWSTEEL", "SAIL", "NMDC"],
    "STEEL_DOWN": ["TATAMOTORS", "M&M", "LT"],
    "MILD_STEEL_UP": ["APOLLOPIPE", "RATNAMANI"],
    "CRUDE_OIL_UP": ["ONGC", "OIL", "GAIL", "RELIANCE"],
    "CRUDE_OIL_DOWN": ["ASIANPAINT", "MRF", "APOLLOTYRE", "INDIGO"],
    "VEG_OIL_UP": ["PATANJALI", "ADANIWILMAR", "GODREJAGRO"],
    "VEG_OIL_DOWN": ["HINDUNILVR", "MARICO", "NESTLEIND", "BRITANNIA"],
    "SUGAR_CORN_UP": ["BALRAMCHIN", "DALMIASUG", "RENUKA", "UPL"],
    "RICE_WHEAT_UP": ["KRBL", "LTFOODS", "ITC", "DABUR"],
    "GOLD_UP": ["TITAN", "KALYANKJIL", "SENCO", "RAJESHEXPO"]
}

# === 4. GOVT SCHEME MAP (8 Schemes) ===
GOVT_SCHEME_MAP = {
    "PLI": [("DIXON", "DIXON"), ("KAYNES", "KAYNES"), ("M&M", "M&M")],
    "Make in India": [("HAL", "HAL"), ("BEL", "BEL"), ("RVNL", "RVNL")],
    "Solar": [("TATAPOWER", "TATAPOWER"), ("ADANIGREEN", "ADANIGREEN")],
    "Gati Shakti": [("LT", "LT"), ("RVNL", "RVNL"), ("ACC", "ACC")],
    "Digital India": [("TCS", "TCS"), ("INFY", "INFY")],
    "Defence": [("HAL", "HAL"), ("BEL", "BEL")],
    "FAME EV": [("TATAMOTORS", "TATAMOTORS"), ("M&M", "M&M")],
    "PM Awas": [("ACC", "ACC"), ("ULTRACEMCO", "ULTRACEMCO")]
}

# === 5. ADANI TRACKER ===
ADANI_KEYWORDS = ["adani", "gautam adani", "adani group", "bjp", "election", "modi", "sarkar", "government"]

# === 6. AFFORDABLE STOCK POOL (Under ₹1500 + High Liquidity) ===
AFFORDABLE_POOL = [
    "ZOMATO", "IRFC", "SUZLON", "NHPC", "TATAPOWER", "YESBANK", "PNB", "BANKBARODA",
    "CANBK", "UCOBANK", "ITC", "TATAMOTORS", "UPL", "RENUKA", "KRBL", "DALMIASUG",
    "GAIL", "ONGC", "OIL", "RATNAMANI", "APOLLOPIPE", "KEC", "BALRAMCHIN", "SENCO",
    "RAJESHEXPO", "KALYANKJIL", "MARICO", "PATANJALI", "VBL", "TATACONSUM", "DIXON",
    "KAYNES", "CGPOWER", "RVNL", "BEL", "M&M", "SBIN", "ICICIBANK", "HDFCBANK", "ACC",
    "JSWSTEEL", "TATASTEEL", "VEDL", "HINDALCO", "SAIL", "NMDC", "GODREJAGRO", "LTFOODS",
    "HAL", "LT", "TCS", "RELIANCE", "HINDUNILVR", "ASIANPAINT", "BRITANNIA", "NESTLEIND",
    "APOLLOTYRE", "INDIGO", "MRF", "TITAN", "BHARATFORG", "SIEMENS", "ABB", "POLYCAB"
]

# === 7. STOCK DATA FETCHER (Yahoo Finance + Smart Filters) ===
def get_stock_data(symbol):
    try:
        time.sleep(random.uniform(0.3, 0.8))
        df = yf.download(f"{symbol}.NS", period="6mo", progress=False)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        
        cp = round(float(df['Close'].iloc[-1]), 2)
        
        # STRICT FILTER: Budget Friendly (Max ₹1500)
        if cp > 1500: return None
        
        sma20 = round(float(df['Close'].rolling(20).mean().iloc[-1]), 2)
        sma50 = round(float(df['Close'].rolling(50).mean().iloc[-1]), 2)
        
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
        
        # Smart Money Check
        avg_vol = df['Volume'].tail(10).mean()
        today_vol = df['Volume'].iloc[-1]
        stealth = "Smart Money (High Volume)" if today_vol > (avg_vol * 1.5) else "Normal activity"
        
        # FILTER: Only show strong setups
        if sig != "BUY" and pat == "Normal":
            return None
            
        # Position Sizing for ₹2000 Profit
        profit_per_share = tgt - cp
        risk_per_share = cp - sl
        shares_for_target = int(2000 / profit_per_share) if profit_per_share > 0 else 0
        max_loss = int(shares_for_target * risk_per_share) if shares_for_target > 0 else 0
        
        # Adani Political Risk Tag
        is_adani = symbol.startswith("ADANI") or symbol == "ATGL"
        political_risk = "⚠️ POLITICAL RISK" if is_adani else ""
        
        # Budget Tag
        budget_tag = "💰 Budget Pick" if cp < 500 else ""
        
        return {
            "Name": symbol, "Price": cp, "Pattern": pat, "Stealth": stealth,
            "SL": sl, "Target": tgt, "Shares": shares_for_target, "MaxLoss": max_loss,
            "Signal": sig, "PoliticalRisk": political_risk, "BudgetTag": budget_tag
        }
    except:
        return None

# === 8. REASON GENERATOR (Kyun kharidna hai?) ===
def get_reason(symbol, data, news_titles):
    reasons = []
    if data['Stealth'] == "Smart Money (High Volume)": reasons.append("Bade players khareed rahe hain")
    if "Hammer" in data['Pattern']: reasons.append("Gira tha ab uthne wala hai")
    elif "Doji" in data['Pattern']: reasons.append("Market confuse hai, breakout aayega")
    if data['Signal'] == "BUY": reasons.append("Uptrend mein hai")
    
    for n in news_titles:
        if symbol.lower() in n.lower():
            reasons.append(f"News: {n[:40]}")
            break
            
    return " | ".join(reasons) if reasons else "Strong Technical Setup"

# === 9. MAIN EXECUTION ===
try:
    print("🔄 Starting Ultimate Desi DTrader (Combined Final Version)...")
    
    # Fetch News First (For Reason Generator + News Mapping)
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
        "https://news.google.com/rss/search?q=Adani+OR+BJP+OR+Election+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=won+contract+OR+received+order+OR+expansion+plan+OR+capex+when:3d&hl=en-IN&gl=IN&ceid=IN:en"
    ]
    
    all_news = []
    scheme_alerts = []
    adani_alerts = []
    contract_alerts = []
    news_mapped_alerts = []
    
    def fetch_feed(u):
        try: return feedparser.parse(u).entries[:2]
        except: return []
    
    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch_feed, feeds))
    
    for entries in results:
        for e in entries:
            t = e.title.lower()
            all_news.append(e.title)
            sent = get_sentiment(e.title)
            
            # Adani/Political tracking
            if any(kw in t for kw in ADANI_KEYWORDS):
                adani_alerts.append(f"🔴 {sent} {e.title}")
            
            # Scheme detection (with stock mapping)
            for sch, stkl in GOVT_SCHEME_MAP.items():
                if sch.lower() in t:
                    recs = [f"{d} @ ₹{get_stock_data(s)['Price']}" for d, s in stkl[:2] if get_stock_data(s)]
                    if recs: 
                        scheme_alerts.append(f"🇮🇳 {sch} Scheme: {e.title[:50]}... Stocks: {', '.join([d for d,s in stkl[:2]])}")
                    break
            
            # Contract detection
            if any(kw in t for kw in ["won contract", "received order", "expansion", "capex", "bagged order"]):
                contract_alerts.append(f"🏗️ {sent} {e.title[:60]}")
            
            # News to Stock Mapping (from Script 1)
            related = []
            for keyword, stocks in NEWS_STOCK_MAP.items():
                if keyword in t:
                    related.extend(stocks)
            related = list(set(related))[:4]
            if related:
                stock_text = f"👉 Watch: {', '.join(related)}"
                if "fii" in t or "dii" in t:
                    news_mapped_alerts.append(f"🔵 {sent} {e.title}\n   {stock_text}")
                elif "rbi" in t or "repo" in t or "sebi" in t:
                    news_mapped_alerts.append(f"🏛️ {sent} {e.title}\n   {stock_text}")
                else:
                    news_mapped_alerts.append(f"📰 {sent} {e.title}\n   {stock_text}")
    
    scheme_alerts = list(set(scheme_alerts))[:3]
    adani_alerts = list(set(adani_alerts))[:3]
    contract_alerts = list(set(contract_alerts))[:3]
    news_mapped_alerts = list(set(news_mapped_alerts))[:5]

    # Fetch Stocks
    market_data = [d for s in AFFORDABLE_POOL if (d := get_stock_data(s))]
    market_data.sort(key=lambda x: x['Price'])
    top_picks = market_data[:5]
    
    msg = "🌊 IQBAL PRO MASTER RADAR (Combined Final)\n\n"
    msg += "Note: Sirf ₹1500 se kam ke shares + News Mapped + Commodity Impact\n\n"
    
    if top_picks:
        msg += "🔥 TOP 5 PICKS (Saste aur Strong):\n\n"
        for r in top_picks:
            reason = get_reason(r['Name'], r, all_news)
            msg += f"📌 {r['Name']} @ ₹{r['Price']} {r['PoliticalRisk']} {r['BudgetTag']}\n"
            msg += f"   💡 KYUN? {reason}\n"
            msg += f"   📊 Pattern: {r['Pattern']} | {r['Stealth']}\n"
            msg += f"   🎯 Target: ₹{r['Target']} | 🛑 SL: ₹{r['SL']}\n"
            msg += f"   💰 ₹2000 Profit ke liye: {r['Shares']} shares (Max Loss: ₹{r['MaxLoss']})\n"
            msg += f"   🔗 Screener: https://www.screener.in/company/{r['Name']}/\n\n"
    else:
        msg += "⚠️ Aaj koi strong sasta mauka nahi mila. Cash bacha kar rakho.\n\n"
    
    # Commodities
    macro_assets = {
        "GOLD": "GC=F", "SILVER": "SI=F", "CRUDE_OIL": "CL=F", "USD_INR": "USDINR=X",
        "STEEL": "STEEL=F", "WHEAT": "ZW=F", "SUGAR": "SB=F", "CORN": "ZC=F", "VEG_OIL": "ZL=F"
    }
    
    macro_msg = ""
    impact_lines = []
    
    for name, ticker in macro_assets.items():
        try:
            hist = yf.download(ticker, period="1mo", progress=False)["Close"]
            cl = hist.iloc[:, 0] if isinstance(hist, pd.DataFrame) else hist
            mom = ((float(cl.iloc[-1]) / float(cl.iloc[-5])) - 1) * 100
            trend = "📈 UP" if mom > 0 else "📉 DOWN"
            macro_msg += f"• {name}: {round(mom, 1)}% {trend}\n"
            
            key = None
            if name == "CRUDE_OIL": key = "CRUDE_OIL_UP" if mom > 3 else ("CRUDE_OIL_DOWN" if mom < -3 else None)
            elif name == "VEG_OIL": key = "VEG_OIL_UP" if mom > 1.5 else None
            elif name in ["SUGAR", "CORN"]: key = "SUGAR_CORN_UP" if mom > 1.5 else None
            elif name in ["WHEAT", "RICE"]: key = "RICE_WHEAT_UP" if mom > 1.5 else None
            elif name == "SILVER": key = "SILVER_UP" if mom > 2 else ("SILVER_DOWN" if mom < -2 else None)
            elif name == "STEEL": key = "STEEL_UP" if mom > 2 else ("STEEL_DOWN" if mom < -2 else None)
            elif name == "GOLD": key = "GOLD_UP" if mom > 2 else None
            
            if key and key in COMMODITY_MAP:
                label = key.replace("_UP", " BADH RAHA HAI").replace("_DOWN", " GIR RAHA HAI").replace("_", " ")
                impact_lines.append(f"🌊 {label} ({round(mom,1)}%) → {', '.join(COMMODITY_MAP[key])}")
        except: pass
    
    if macro_msg:
        msg += "🌍 GLOBAL CUES:\n" + macro_msg + "\n"
    if impact_lines:
        msg += "🌊 COMMODITY IMPACT:\n" + "\n".join(impact_lines) + "\n\n"
    
    if adani_alerts:
        msg += "🔴 ADANI/POLITICAL NEWS:\n" + "\n".join(adani_alerts) + "\n\n"
        msg += "⚠️ NOTE: Adani stocks political risk ke saath aate hain. Election time mein savdhan raho.\n\n"
    
    if scheme_alerts:
        msg += "🇮🇳 GOVT SCHEMES:\n" + "\n".join(scheme_alerts) + "\n\n"
    
    if contract_alerts:
        msg += "🏗️ CONTRACTS/EXPANSION:\n" + "\n".join(contract_alerts) + "\n\n"
    
    if news_mapped_alerts:
        msg += "📰 NEWS MAPPED TO STOCKS:\n" + "\n".join(news_mapped_alerts) + "\n\n"

    msg += "💡 DOST KI SALAH:\n"
    msg += "1. Max ₹10,000 ek trade mein lagana\n"
    msg += "2. SL-M (Stop Loss Market) zaroor lagana\n"
    msg += "3. Hope trading nahi, rule follow karna!\n"
    msg += "4. Sirf CNC Delivery. Intraday/F&O se door raho.\n"
    msg += "5. Angel One app mein live price dekh kar hi order lagana."
    
    send_telegram(msg)
    print("✅ Done! Message sent.")

except Exception as e:
    error_msg = f"🚨 SYSTEM CRASHED!\nError: {str(e)}"
    print(error_msg)
    send_telegram(error_msg)
