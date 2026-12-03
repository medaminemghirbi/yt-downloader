# realip_reaper_silent.py
# pip install requests dnspython colorama

import requests, socket, sys, threading, json
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)  # â† Ø¨Ø§ÙŠ Ø¨Ø§ÙŠ ØªØ­Ø°ÙŠØ±Ø§Øª

from colorama import init, Fore, Style
init(autoreset=True)

if len(sys.argv) != 2:
    print(f"{Fore.RED}Usage: python3 realip_reaper_silent.py target.com ðŸ˜ˆ")
    sys.exit(1)

target = sys.argv[1].strip().lower()
print(f"{Fore.RED}â•”â•â•â•â•— RealIP-Reaper SILENT v9.13 ðŸ˜ˆ â•¦â•â•—")
print(f"{Fore.RED}â•šâ•â•â•â• Slaughtering {target}... â•©â•â•\n")

headers = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
session = requests.Session()
session.headers.update(headers)
session.verify = False   # â† ÙƒØ¯Ù‡ Ù…ÙÙŠØ´ ÙˆÙ„Ø§ ØªØ­Ø°ÙŠØ± ØªØ§Ù†ÙŠ Ø£Ø¨Ø¯Ø§Ù‹

def p(ip, src=""):
    print(f"{Fore.GREEN}[+] {src} â†’ {ip}")

# 1 CrimeFlare
def crimeflare():
    try:
        r = session.get(f"https://www.crimeflare.org/cfs.html#{target}", timeout=7)
        if "Origin IP" in r.text:
            ip = r.text.split("Origin IP : ")[1].split("<")[0]
            p(ip, "CrimeFlare")
    except: pass

# 2 crt.sh
def crtsh():
    try:
        r = session.get(f"https://crt.sh/?q=%25.{target}&output=json", timeout=20).json()
        found = set()
        for e in r:
            name = e['name_value'].strip().lower().lstrip("*.")
            if target in name and name not in found:
                try:
                    ip = socket.gethostbyname(name)
                    p(ip, f"crt.sh [{name.split('.')[0]}]")
                    found.add(name)
                except: pass
    except: pass

# 3 Subdomain leaks
def sub_leaks():
    subs = ["direct","origin","api","mail","webmail","autodiscover","owa","vpn","remote","admin","cpanel","ftp","db","dev","test","staging","backup"]
    for s in subs:
        try:
            ip = socket.gethostbyname(f"{s}.{target}")
            p(ip, f"SubLeak [{s}.{target}]")
        except: pass

# 4 ViewDNS
def viewdns():
    try:
        r = session.get(f"https://viewdns.info/iphistory/?domain={target}").text
        for line in r.split("<td>"):
            if "." in line and len(line.split(".")) == 4:
                ip = line.split("</td>")[0].split(">")[-1].strip()
                if ip and ip != "No":
                    p(ip, "ViewDNS")
    except: pass

# Execute silently & brutally
threads = []
for func in [crimeflare, crtsh, sub_leaks, viewdns]:
    t = threading.Thread(target=func, daemon=True)
    t.start()
    threads.append(t)

for t in threads:
    t.join()

print(f"\n{Fore.RED}[!] {target} has been silently annihilated.")
print(f"{Fore.RED}    Real origin IPs above. Go fuck their world ðŸ˜ˆðŸ’€")
