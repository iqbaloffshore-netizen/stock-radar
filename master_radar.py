import pandas as pd, datetime, feedparser, requests, os, re, logging, time, random
import yfinance as yf
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

logging.getLogger('yfinance').setLevel(logging.CRITICAL)

TG_TOKEN = "9090083594:AAEx5b0stvrE_74K8eQvIi2nOcBdZnStri8"
TG_CHAT = "5231255872"

# === 1. TELEGRAM SENDER (Clean Text + Chunking) ===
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

# === 2. AFFORDABLE STOCK POOL (Under ₹1500) ===
AFFORDABLE_POOL = [
    "ZOMATO", "IRFC", "SUZLON", "NHPC", "TATAPOWER", "YESBANK", "PNB", "BANKBARODA", 
    "CANBK", "UCOBANK", "ITC", "TATAMOTORS", "UPL", "RENUKA", "KRBL", "DALMIASUG", 
    "GAIL", "ONGC", "OIL", "RATNAMANI", "APOLLOPIPE", "KEC", "BALRAMCHIN", "SENCO", 
    "RAJESHEXPO", "KALYANKJIL", "MARICO", "PATANJALI", "VBL", "TATACONSUM", "DIXON", 
    "KAYNES", "CGPOWER", "RVNL", "BEL", "M&M", "SBIN", "ICICIBANK", "HDFCBANK", "ACC", 
    "JSWSTEEL", "TATASTEEL", "VEDL", "HINDALCO", "SAIL", "NMDC", "GODREJAGRO", "LTFOODS"
]

# === 3. STOCK DATA FETCHER (Yahoo Finance + Reasons + Sizing) ===
def get_stock_data(symbol):
    try:
        time.sleep(random.uniform(0.3, 0.8))
        df = yf.download(f"{symbol}.NS", period="6mo", progress=False)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        
        cp = round(float(df['Close'].iloc[-1]), 2)
        
        # FILTER: Budget Friendly (Max ₹1500)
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
        pat = "Normal Price Action"
        if rng > 0 and (body / rng) < 0.15: pat = "Market Confused (Doji)"
        elif (min(float(curr['Open']), float(curr['Close'])) - float(curr['Low'])) > (2 * body): pat = "Gira tha, ab uthne wala (Hammer)"
        
        # Smart Money Check
        avg_vol = df['Volume'].tail(10).mean()
        today_vol = df['Volume'].iloc[-1]
        stealth = "Bade log chupchap khareed rahe hain" if today_vol > (avg_vol * 1.5) else "Normal activity"
        
        # FILTER: Only show strong setups
        if sig != "BUY" and pat == "Normal Price Action":
            return None
            
        # Position Sizing for ₹2000 Target
        profit_per_share = tgt - cp
        risk_per_share = cp - sl
        shares_for_target = int(2000 / profit_per_share) if profit_per_share > 0 else 0
        max_loss = int(shares_for_target * risk_per_share) if shares_for_target > 0 else 0
        
        # Reason Generator
        reasons = []
        if stealth == "Bade log chupchap khareed rahe hain": reasons.append("Smart Money Entry")
        if "Hammer" in pat: reasons.append("Strong Reversal Pattern")
        if sig == "BUY": reasons.append("Uptrend (SMA20/50 Cross)")
        reason_text = " | ".join(reasons) if reasons else "Technical Breakout"
        
        return {
            "Name": symbol, "Price": cp, "Pattern": pat, "Stealth": stealth,
            "SL": sl, "Target": tgt, "Shares": shares_for_target, "MaxLoss": max_loss,
            "Reason": reason_text
        }
    except:
        return None

# === 4. MAIN EXECUTION ===
try:
    print("🔄 Scanning Market Ocean for Affordable Gems...")
    market_data = [d for s in AFFORDABLE_POOL if (d := get_stock_data(s))]
    market_data.sort(key=lambda x: x['Price'])
    top_picks = market_data[:5] # Top 5 best opportunities
    
    msg = "🌊 SAMUNDAR SE NIKLE HAIN YE HEERE (Saste aur Strong)\n\n"
    msg += "Note: Sirf wo shares jo ₹1500 se kam hain aur jinke upar jaane ke chances hain.\n\n"
    
    if not top_picks:
        msg += "⚠️ Aaj koi strong sasta mauka nahi mila.\nMarket thoda weak hai. Cash bacha kar rakho.\n\n"
    else:
        for r in top_picks:
            msg += f"🔥 {r['Name']} (Price: ₹{r['Price']})\n"
            msg += f"💡 Kyun? {r['Reason']}\n"
            msg += f"🎯 Target: ₹{r['Target']} | 🛑 Stop Loss: ₹{r['SL']}\n"
            msg += f"💰 ₹2000 Profit ke liye: {r['Shares']} shares lo.\n"
            msg += f"⚠️ Max Nuksan: ₹{r['MaxLoss']}\n"
            msg += f"🔗 Screener: https://www.screener.in/company/{r['Name']}/\n\n"

    # === 5. COMMODITY OCEAN (Silver, Steel, Agri, Crude) ===
    macro_assets = {
        "GOLD": "GC=F", "SILVER": "SI=F", "CRUDE_OIL": "CL=F", "USD_INR": "USDINR=X",
        "STEEL": "STEEL=F", "WHEAT": "ZW=F", "SUGAR": "SB=F", "CORN": "ZC=F", "VEG_OIL": "ZL=F"
    }
    
    COMMODITY_MAP = {
        "SILVER_UP": ["HINDALCO", "VEDL", "TATASTEEL"],
        "STEEL_UP": ["TATASTEEL", "JSWSTEEL", "SAIL", "NMDC"],
        "CRUDE_OIL_UP": ["ONGC", "OIL", "GAIL"],
        "CRUDE_OIL_DOWN": ["ASIANPAINT", "MRF", "APOLLOTYRE", "INDIGO"],
        "VEG_OIL_UP": ["PATANJALI", "ADANIWILMAR", "GODREJAGRO"],
        "SUGAR_CORN_UP": ["BALRAMCHIN", "DALMIASUG", "RENUKA", "UPL"],
        "RICE_WHEAT_UP": ["KRBL", "LTFOODS", "ITC", "DABUR"]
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
            elif name == "SILVER": key = "SILVER_UP" if mom > 2 else None
            elif name == "STEEL": key = "STEEL_UP" if mom > 2 else None
            
            if key and key in COMMODITY_MAP:
                label = key.replace("_UP", " BADH RAHA HAI").replace("_DOWN", " GIR RAHA HAI").replace("_", " ")
                impact_lines.append(f"🌊 {label} ({round(mom,1)}%) → {', '.join(COMMODITY_MAP[key])}")
        except: pass

    if macro_msg:
        msg += "🌍 GLOBAL CUES:\n" + macro_msg + "\n"
    if impact_lines:
        msg += "🌊 COMMODITY IMPACT:\n" + "\n".join(impact_lines) + "\n\n"

    # === 6. NEWS & SCHEME RADAR (Including NAUKRI/HIRING TRACKER) ===
    feeds = [
        "https://pib.gov.in/rssfeed.aspx", "https://www.rbi.org.in/scripts/notifications/rss.xml",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://www.livemint.com/rss/politics", "https://www.business-standard.com/rss/policy-10233.rss",
        # === NAUKRI/HIRING & PROFIT TRACKER ADDED HERE ===
        "https://news.google.com/rss/search?q=quarterly+results+OR+net+profit+OR+hiring+OR+layoffs+OR+expansion+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=company+expansion+OR+new+plant+OR+capacity+increase+when:3d&hl=en-IN&gl=IN&ceid=IN:en",
        # === END OF NEW FEEDS ===
        "https://news.google.com/rss/search?q=India+Budget+OR+PLI+Scheme+OR+Capex+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Defence+Tender+OR+HAL+Order+OR+BEL+Contract+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=FII+DII+Data+OR+Foreign+Investment+India+when:1d&hl=en-IN&gl=IN&ceid=IN:en"
    ]
    
    news_alerts, scheme_alerts, hiring_alerts = [], [], []
    SCHEME_MAP = {"PLI": ["DIXON", "KAYNES"], "Make in India": ["HAL", "BEL"], "Solar": ["TATAPOWER", "ADANIGREEN"]}
    
    def fetch_feed(u):
        try: return feedparser.parse(u).entries[:2]
        except: return []

    with ThreadPoolExecutor(max_workers=10) as ex: 
        results = list(ex.map(fetch_feed, feeds))

    for entries in results:
        for e in entries:
            t = e.title.lower()
            
            # === HIRING & PROFIT DETECTOR LOGIC ===
            if any(kw in t for kw in ["hiring", "layoffs", "quarterly results", "net profit", "expansion"]):
                if "layoff" in t or "loss" in t or "profit fall" in t:
                    hiring_alerts.append(f"🔴 BEARISH (Trouble): {e.title[:60]}...")
                elif "hiring" in t or "profit rise" in t or "expansion" in t or "results beat" in t:
                    hiring_alerts.append(f"🟢 BULLISH (Growth): {e.title[:60]}...")
            # === END OF HIRING LOGIC ===

            for sch, stkl in SCHEME_MAP.items():
                if sch.lower() in t:
                    scheme_alerts.append(f"🇮🇳 {sch} Scheme News: {e.title[:50]}...")
                    break
            if any(kw in t for kw in ["fii", "dii", "foreign investment"]):
                news_alerts.append(f"🔵 FII/DII: {e.title[:50]}...")
            elif any(kw in t for kw in ["rbi", "sebi", "budget"]):
                news_alerts.append(f"🏛️ Policy: {e.title[:50]}...")

    if hiring_alerts: msg += "💼 HIRING & PROFITS:\n" + "\n".join(list(set(hiring_alerts))[:3]) + "\n\n"
    if scheme_alerts: msg += "🇮🇳 GOVT SCHEMES:\n" + "\n".join(list(set(scheme_alerts))[:3]) + "\n\n"
    if news_alerts: msg += "📰 LIVE NEWS:\n" + "\n".join(list(set(news_alerts))[:4]) + "\n\n"

    msg += "💡 DOST KI SALAH:\n"
    msg += "1. Max ₹10,000 ek trade mein lagana.\n"
    msg += "2. Angel One mein SL-M (Stop Loss Market) zaroor lagana.\n"
    msg += "3. Hope trading nahi, rule follow karna!"
    
    send_telegram(msg)
    print("✅ Done! Message sent.")

except Exception as e:
    error_msg = f"🚨 SYSTEM CRASHED!\nError: {str(e)}"
    print(error_msg)
    send_telegram(error_msg)
