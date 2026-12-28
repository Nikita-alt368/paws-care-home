# PAWS • CARE • HOME — Pet Adoption Shelter Management System

**Live Website:** [https://nikita-alt368-paws-care-home-app-zw9pd0.streamlit.app](https://nikita-alt368-paws-care-home-app-zw9pd0.streamlit.app)

A 100% pure Python web application built with **Streamlit** and **SQLite3**, featuring separate **User** and **Admin** login portals with strict Role-Based Access Control (RBAC).

**Submitted by:** Nikita Bhutia (R56454) & Jatin Sharma (R55730)  
**Submitted to:** Atul Sir

---

## Features

- **Separate Login Portals:** Dedicated **User Login Portal** (sign in & self-signup) and **Admin Login Portal** (cross-portal logins blocked).
- **Secure Password Storage:** Salted `PBKDF2-HMAC-SHA256` hashing via Python's built-in `hashlib`, `hmac`, and `secrets`.
- **Role-Based Access Control (RBAC):**
  - **Only Admin** can add/update pets, register adopters manually, load demo data, view all records/accounts, and approve/reject adoption requests.
  - **Users** can browse/search pets, submit adoption requests for their own account, track their request status, and update their profile.
- **Duplicate-Adoption Safeguards:** Blocks requests for already-adopted pets, blocks duplicate pending requests, and automatically rejects competing pending requests upon approval.

---

## Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

- **Local default Admin login:** `admin` / `admin123` (hidden automatically when `SHELTER_ADMIN_PASSWORD` is configured).

---

## Deploy Publicly (Free — Streamlit Community Cloud)

1. Push `app.py`, `database.py`, `requirements.txt`, `README.md`, and `.gitignore` to a **public GitHub repository**.
2. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub.
3. Click **Create app** → choose your repository → Main file path: `app.py` → **Deploy**.
4. In **App Settings → Secrets**, add a strong password:
   ```toml
   SHELTER_ADMIN_PASSWORD = "YourStrongPassword123!"
   ```
5. Share your live `https://<your-app>.streamlit.app` URL — anyone can open it on Edge, Chrome, Firefox, Safari, or mobile.

> **Important Database Note:** On free cloud platforms like Streamlit Community Cloud, the local `shelter.db` file resets when the app restarts or sleeps. For permanent production data across restarts, connect a hosted database (e.g., PostgreSQL / Supabase / Turso).

---

## Make It Searchable on Microsoft Edge (Bing) & Google

1. Once deployed, copy your live public URL (`https://<your-app>.streamlit.app` or a custom domain).
2. **For Microsoft Edge / Bing:** Submit your URL at [Bing Webmaster Tools](https://www.bing.com/webmasters).
3. **For Google:** Submit your URL at [Google Search Console](https://search.google.com/search-console).
4. Search engines crawl and index newly submitted URLs over several days to weeks (not instantaneously).
