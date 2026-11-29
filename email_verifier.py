import re
import socket
import subprocess
import smtplib
import shutil

DISPOSABLE_DOMAINS = {
    "mailinator.com", "tempmail.com", "guerrillamail.com", "10minutemail.com",
    "trashmail.com", "sharklasers.com", "dispostable.com", "fakeinbox.com",
    "yopmail.com", "getnada.com"
}

# Known bounced/blocked addresses or misconfigured servers to always skip
KNOWN_BOUNCED_EMAILS = {
    "dr.sharma.apexjaipur@gmail.com",
    "jaipur@goldsgym.in",
    "info@youdent.in",
    "sales@ashianahousing.com",
    "info@eternalheart.org",
    "hiring@prohed.com"
}

def get_mx_host(domain):
    """Resolves primary MX host using nslookup (cross-platform Windows & Linux)."""
    nslookup_bin = shutil.which("nslookup")
    if not nslookup_bin:
        return None
    try:
        res = subprocess.run(
            [nslookup_bin, "-type=mx", domain],
            capture_output=True, text=True, timeout=6
        )
        mx_candidates = []
        for line in res.stdout.splitlines():
            line_l = line.lower()
            if "mail exchanger" in line_l:
                parts = line.split("=")
                if len(parts) > 1:
                    host = parts[-1].strip().rstrip(".")
                    # Format might be: "10 alt1.gmail-smtp-in.l.google.com" or just host
                    tokens = host.split()
                    pref = int(tokens[0]) if len(tokens) > 1 and tokens[0].isdigit() else 10
                    mx_name = tokens[-1].rstrip(".")
                    mx_candidates.append((pref, mx_name))
            elif "mx preference" in line_l and "mail exchanger" not in line_l:
                # Windows nslookup sometimes splits preference and exchanger
                pass
        if mx_candidates:
            mx_candidates.sort(key=lambda x: x[0])
            return mx_candidates[0][1]
    except Exception:
        pass
    return None

def smtp_verify_mailbox(email, mx_host):
    """Performs a non-intrusive SMTP RCPT TO check (no email sent) to catch 550/554 bounces."""
    try:
        server = smtplib.SMTP(mx_host, 25, timeout=6)
        server.helo("gmail.com")
        server.mail("verify@gmail.com")
        code, msg = server.rcpt(email)
        server.quit()
        msg_str = msg.decode("utf-8", errors="ignore") if isinstance(msg, bytes) else str(msg)
        if code in (250, 251):
            return True, f"SMTP Verified ({code})"
        elif code >= 500:
            return False, f"SMTP Rejected ({code}: {msg_str[:80]})"
        else:
            # 4xx greylisting / temp defer — allow cautiously
            return True, f"SMTP Temp/Defer ({code})"
    except Exception:
        # Port 25 outbound may be blocked by local ISP (common on residential WiFi);
        # GitHub Actions / cloud runners may allow port 25. Fall back to MX existence check.
        return True, "MX Valid (Port 25 check skipped/blocked by ISP)"

def is_valid_email(email, check_smtp=True):
    if not email or not isinstance(email, str):
        return False, "Empty or invalid string"

    email = email.strip().lower()

    if email in KNOWN_BOUNCED_EMAILS:
        return False, "Known bounced or blocked email address"

    # 1. Regex Syntax Check
    pattern = r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$'
    if not re.match(pattern, email):
        return False, "Invalid email syntax format"

    domain = email.split('@')[1]

    # 2. Check for disposable/throwaway domains
    if domain in DISPOSABLE_DOMAINS:
        return False, "Disposable or temporary email domain"

    # 3. DNS Host / MX Check
    mx_host = get_mx_host(domain)
    if not mx_host:
        try:
            socket.gethostbyname(domain)
        except Exception:
            return False, f"Domain '{domain}' has no MX or DNS A record"
        return True, "DNS A record active (MX lookup unavailable)"

    # 4. Optional live SMTP RCPT handshake
    if check_smtp:
        return smtp_verify_mailbox(email, mx_host)

    return True, f"Valid MX host: {mx_host}"

if __name__ == "__main__":
    test_emails = [
        "dr.sharma.apexjaipur@gmail.com",
        "hr@techtail.in",
        "fakeuser@fake123abcxyz99.com",
        "jaipur@goldsgym.in"
    ]
    for em in test_emails:
        valid, reason = is_valid_email(em)
        print(f"{em} -> Valid: {valid} ({reason})")
