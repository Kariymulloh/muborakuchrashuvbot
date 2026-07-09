import os
import base64
import requests

GITHUB_USERNAME = "kariymulloh"
REPO_NAME = "muborak"
IS_PRIVATE = True  # We default to Private for security, but user can change it.

FILES_TO_UPLOAD = [
    "bot.py",
    "config.py",
    "database.py",
    ".env.example",
    ".gitignore",
    "requirements.txt",
    "Procfile",
    "railway.json"
]

def main():
    print("=== GitHub Upload Tool (No Git required) ===")
    
    # Get PAT token
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        token = input("GitHub Personal Access Token (PAT) kiriting: ").strip()
    
    if not token:
        print("Xatolik: Token kiritilmadi!")
        return

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }

    # 1. Create Repository
    create_url = "https://api.github.com/user/repos"
    payload = {
        "name": REPO_NAME,
        "private": IS_PRIVATE,
        "description": "Telegram bot project"
    }
    
    print(f"GitHubda yangi repositoriy yaratilmoqda: {REPO_NAME}...")
    res = requests.post(create_url, json=payload, headers=headers)
    
    if res.status_code == 201:
        print(f"Muvaffaqiyatli yaratildi: https://github.com/{GITHUB_USERNAME}/{REPO_NAME}")
    elif res.status_code == 422:
        print(f"Repositoriy '{REPO_NAME}' allaqachon mavjud. Fayllarni yuklashga o'tilmoqda...")
    else:
        print(f"Xatolik yuz berdi ({res.status_code}): {res.text}")
        # If we failed to create it and it doesn't exist, we might not be able to push. 
        # But we'll try uploading anyway in case it already exists.

    # 2. Upload Files
    for filename in FILES_TO_UPLOAD:
        if not os.path.exists(filename):
            print(f"Fayl topilmadi, o'tkazib yuborilmoqda: {filename}")
            continue
            
        print(f"Yuklanmoqda: {filename}...")
        with open(filename, "rb") as f:
            content_bytes = f.read()
            content_b64 = base64.b64encode(content_bytes).decode("utf-8")
            
        file_url = f"https://api.github.com/repos/{GITHUB_USERNAME}/{REPO_NAME}/contents/{filename}"
        
        # Check if file already exists in repo to get its SHA (needed for updates)
        sha = None
        check_res = requests.get(file_url, headers=headers)
        if check_res.status_code == 200:
            sha = check_res.json().get("sha")
            
        file_payload = {
            "message": f"Add {filename}" if not sha else f"Update {filename}",
            "content": content_b64
        }
        if sha:
            file_payload["sha"] = sha
            
        upload_res = requests.put(file_url, json=file_payload, headers=headers)
        if upload_res.status_code in [200, 201]:
            print(f"Muvaffaqiyatli yuklandi: {filename}")
        else:
            print(f"Yuklashda xatolik ({filename}): {upload_res.status_code} - {upload_res.text}")

    print("\nBarcha ishlar yakunlandi!")

if __name__ == "__main__":
    main()
