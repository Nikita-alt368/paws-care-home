"""
=============================================================================
PET ADOPTION SHELTER MANAGEMENT SYSTEM ("PAWS • CARE • HOME")
Module: app.py
Description: Cross-browser Streamlit web interface (100% Pure Python) with
             separate User and Admin login portals and strict Role-Based
             Access Control (RBAC).
Authors: Nikita Bhutia (R56454) & Jatin Sharma (R55730)
Submitted to: Atul Sir
=============================================================================
"""

import pandas as pd
import streamlit as st

import database

# =============================================================================
# 1. PAGE CONFIG, SESSION HELPERS & RBAC GUARDS
# =============================================================================

st.set_page_config(
    page_title="PAWS • CARE • HOME | Pet Adoption Shelter Management System",
    page_icon="🐾",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": (
            "PAWS • CARE • HOME — Pet Adoption Shelter Management System. "
            "Browse available pets, submit adoption requests, and manage shelter "
            "records with separate User and Admin portals."
        )
    },
)

# Ensure database schema and default admin account exist on startup
database.init_db()

# Support Streamlit Community Cloud Secrets for custom admin password
# (from_secret=True only applies when the secret itself changes, so password
# changes made inside the Admin Portal are preserved across reruns.)
try:
    if "SHELTER_ADMIN_PASSWORD" in st.secrets and st.secrets["SHELTER_ADMIN_PASSWORD"]:
        secret_pw = str(st.secrets["SHELTER_ADMIN_PASSWORD"])
        database.DEFAULT_ADMIN_PASSWORD = secret_pw
        database.set_admin_password(secret_pw, from_secret=True)
except Exception:
    # No secrets.toml present locally — fall back to environment variable / default
    pass

# Pet type options and emoji placeholders for cards without an uploaded photo
PET_TYPE_OPTIONS = ["Dog", "Cat", "Rabbit", "Bird", "Hamster", "Turtle", "Fish", "Other"]
PET_TYPE_EMOJIS = {
    "dog": "🐶",
    "cat": "🐱",
    "rabbit": "🐰",
    "bird": "🐦",
    "hamster": "🐹",
    "turtle": "🐢",
    "fish": "🐟",
}


def pet_emoji(species):
    """Returns a friendly emoji matching a pet's type."""
    return PET_TYPE_EMOJIS.get(str(species or "").strip().lower(), "🐾")


def render_pet_cards(pets, columns_per_row=3):
    """Renders responsive native Streamlit cards displaying each pet's photo and details."""
    for start in range(0, len(pets), columns_per_row):
        row_pets = pets[start:start + columns_per_row]
        cols = st.columns(columns_per_row)
        for col, pet in zip(cols, row_pets):
            with col:
                with st.container(border=True):
                    if pet.get("photo_data"):
                        st.image(pet["photo_data"], width="stretch")
                    else:
                        st.info(f"{pet_emoji(pet.get('species'))} No photo uploaded yet")

                    st.markdown(f"### {pet_emoji(pet.get('species'))} {pet['name']}")
                    st.write(f"**Special ID:** `{pet['pet_id']}`")
                    st.write(f"**Type:** {pet['species']}")
                    st.write(f"**Breed:** {pet['breed']}")
                    st.write(f"**Age:** {database.format_pet_age(pet.get('age'), pet.get('age_months', 0))}")
                    if pet["status"] == "Available":
                        st.success("Status: Available")
                    else:
                        st.warning("Status: Adopted")


def show_flash_alerts():
    """Renders any queued notification stored in session_state across reruns."""
    if "flash_alert" in st.session_state:
        level, msg = st.session_state.pop("flash_alert")
        if level == "success":
            st.success(msg)
        elif level == "error":
            st.error(msg)
        elif level == "warning":
            st.warning(msg)
        else:
            st.info(msg)


def flash_and_rerun(level, msg):
    """Stores a notification message and immediately refreshes the page."""
    st.session_state["flash_alert"] = (level, msg)
    st.rerun()


def current_user():
    """Returns the currently authenticated user dictionary, or None."""
    return st.session_state.get("auth_user")


def current_role():
    """Returns 'admin', 'user', or None for the active session."""
    user = current_user()
    return user["role"] if user else None


def require_role(required_role):
    """Defense-in-depth guard protecting role-restricted pages."""
    if current_role() != required_role:
        st.error(
            f"Access Denied: This page is restricted to **{required_role.title()}** accounts only."
        )
        return False
    return True


def logout_user():
    """Clears authentication session state and returns to the login portals."""
    for key in ("auth_user", "nav_admin", "nav_user"):
        st.session_state.pop(key, None)
    flash_and_rerun("info", "You have been logged out safely.")


# =============================================================================
# 2. SEPARATE LOGIN PORTALS (USER PORTAL & ADMIN PORTAL)
# =============================================================================

def page_login_portals():
    """Displays separate login portals for Users (Adopters) and Administrators."""
    st.title("🐾 PAWS • CARE • HOME")
    st.subheader("Pet Adoption Shelter Management System")
    st.caption(
        "Cross-browser web portal with separate access for Adopters (Users) "
        "and Shelter Administrators (Admin)."
    )
    st.divider()

    show_flash_alerts()

    user_tab, admin_tab = st.tabs(["👤 User Login Portal", "🛡️ Admin Login Portal"])

    # --- PORTAL 1: USER (ADOPTER) ---
    with user_tab:
        st.markdown("### 👤 Adopter / User Portal")
        st.write(
            "Sign in to browse available pets, search by breed or species, "
            "submit adoption requests, and track your application status."
        )

        mode = st.radio(
            "Select Action:",
            ["Sign In", "Create New User Account"],
            horizontal=True,
            key="user_portal_mode",
        )

        if mode == "Sign In":
            with st.form("form_user_login"):
                u_username = st.text_input("Username", placeholder="Enter your username")
                u_password = st.text_input(
                    "Password", type="password", placeholder="Enter your password"
                )
                u_submit = st.form_submit_button("Sign In as User", type="primary", width="stretch")

                if u_submit:
                    ok, msg, user_data = database.authenticate_user(
                        u_username, u_password, expected_role="user"
                    )
                    if ok:
                        st.session_state["auth_user"] = user_data
                        flash_and_rerun("success", msg)
                    else:
                        st.error(msg)

            st.caption(
                "New here? Switch to **Create New User Account** above to register your free "
                "adopter account. (If demo data was loaded by Admin, try `aarav` / `user123`.)"
            )
        else:
            with st.form("form_user_signup"):
                c1, c2 = st.columns(2)
                with c1:
                    s_name = st.text_input("Full Name *", placeholder="e.g., Riya Verma")
                    s_username = st.text_input(
                        "Choose Username *", placeholder="e.g., riya_verma (3–20 chars)"
                    )
                    s_phone = st.text_input("Phone Number (10 digits) *", placeholder="9876543210")
                with c2:
                    s_email = st.text_input("Email Address *", placeholder="riya@example.com")
                    s_pass = st.text_input(
                        "Password (min 6 chars) *", type="password", placeholder="Create password"
                    )
                    s_confirm = st.text_input(
                        "Confirm Password *", type="password", placeholder="Re-enter password"
                    )

                s_submit = st.form_submit_button(
                    "Create User Account", type="primary", width="stretch"
                )
                if s_submit:
                    ok, msg, user_data = database.register_user_account(
                        s_username, s_name, s_phone, s_email, s_pass, s_confirm
                    )
                    if ok:
                        st.session_state["auth_user"] = user_data
                        flash_and_rerun("success", msg)
                    else:
                        st.error(msg)

    # --- PORTAL 2: ADMIN ---
    with admin_tab:
        st.markdown("### 🛡️ Administrator Portal")
        st.warning(
            "Restricted Area: Only authorized **Administrators** can add/update pets, "
            "manage adopters, and approve or reject adoption requests."
        )

        with st.form("form_admin_login"):
            a_username = st.text_input("Admin Username", placeholder="e.g., admin or your custom username")
            a_password = st.text_input(
                "Admin Password", type="password", placeholder="Enter admin password"
            )
            a_submit = st.form_submit_button("Sign In as Admin", type="primary", width="stretch")

            if a_submit:
                ok, msg, admin_data = database.authenticate_user(
                    a_username, a_password, expected_role="admin"
                )
                if ok:
                    st.session_state["auth_user"] = admin_data
                    flash_and_rerun("success", msg)
                else:
                    st.error(msg)

        if database.is_admin_using_default_password():
            with st.expander("Default Admin Login Info (For Local / Project Demo)"):
                st.write(f"**Username:** `{database.DEFAULT_ADMIN_USERNAME}`")
                st.write("**Password:** `admin123`")
                st.caption(
                    "Security Tip: Sign in and customize this immediately from "
                    "**Admin Security & Admins** in the sidebar (or set `SHELTER_ADMIN_PASSWORD` "
                    "in Streamlit Secrets)."
                )

    st.divider()
    st.caption(
        "Submitted by: **Nikita Bhutia (R56454)** & **Jatin Sharma (R55730)** | "
        "Submitted to: **Atul Sir** | Stack: Python • Streamlit • SQLite3"
    )


# =============================================================================
# 3. SHARED PAGES (ROLE-AWARE)
# =============================================================================

def page_search_pets():
    """Dynamic case-insensitive pet search available to both Admin and User."""
    st.title("🔍 Search Pets")
    st.write("Search by Pet ID, Name, Species, or Breed with optional status filtering.")
    st.divider()

    col_q, col_s = st.columns([3, 2])
    with col_q:
        query = st.text_input(
            "Search Keyword:", placeholder="e.g., Bella, Dog, PET-1001, Persian, Retriever"
        )
    with col_s:
        status_filter = st.selectbox("Filter Status:", ["All", "Available", "Adopted"])

    results = database.search_pets(query=query, status_filter=status_filter)
    st.subheader(f"Search Results ({len(results)} found)")

    if results:
        card_tab, table_tab = st.tabs(["🖼️ Photo Cards", "📊 Table View"])
        with card_tab:
            render_pet_cards(results, columns_per_row=3)
        with table_tab:
            df = pd.DataFrame(results).copy()
            df["age_display"] = [
                database.format_pet_age(r.get("age"), r.get("age_months", 0)) for r in results
            ]
            df = df[["pet_id", "name", "species", "breed", "age_display", "status", "created_at"]]
            df.columns = [
                "Special ID", "Name", "Type", "Breed", "Age", "Status", "Registered On"
            ]
            st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.warning("No pets match your search criteria. Try a different keyword or status.")


# =============================================================================
# 4. ADMIN-ONLY PAGES
# =============================================================================

def page_admin_dashboard():
    """Admin overview with shelter-wide KPIs, workflow guide, and demo loader."""
    if not require_role("admin"):
        return

    st.title("🛡️ Admin Dashboard")
    st.subheader("PAWS • CARE • HOME — Shelter Control Center")
    st.divider()
    show_flash_alerts()

    metrics = database.get_kpi_metrics()
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Pets", metrics["total_pets"])
    c2.metric("Available Pets", metrics["available_pets"])
    c3.metric("Adopted Pets", metrics["adopted_pets"])
    c4.metric("Registered Adopters", metrics["registered_adopters"])
    c5.metric("Pending Requests", metrics["pending_requests"])

    st.divider()
    st.subheader("🔄 6-Step Adoption Workflow")
    st.info(
        "**01 Add Pet** → **02 Browse Pets** → **03 Register Adopter** → "
        "**04 Send Request** → **05 Staff Review** → **06 Update Status**"
    )

    st.subheader("🚀 Quick Demonstration Setup")
    st.write(
        "Populate 5 sample pets, 3 adopters, 2 pending requests, and a demo user account "
        "(`aarav` / `user123`). Works only when the PET, ADOPTER, and REQUEST tables are empty."
    )
    if st.button("📥 Load Sample Demo Data", key="admin_load_demo", type="primary"):
        ok, msg = database.load_sample_demo_data(actor_role=current_role())
        if ok:
            flash_and_rerun("success", msg)
        else:
            st.warning(msg)

    st.divider()
    left, right = st.columns(2)
    with left:
        st.subheader("🐶 Recently Added Pets")
        pets = database.get_all_pets()
        if pets:
            recent = pets[:5]
            df_p = pd.DataFrame(recent).copy()
            df_p["age_display"] = [
                database.format_pet_age(r.get("age"), r.get("age_months", 0)) for r in recent
            ]
            df_p = df_p[["pet_id", "name", "species", "breed", "age_display", "status"]]
            df_p.columns = ["Special ID", "Name", "Type", "Breed", "Age", "Status"]
            st.dataframe(df_p, width="stretch", hide_index=True)
        else:
            st.caption("No pets added yet.")

    with right:
        st.subheader("⏳ Pending Adoption Requests")
        reqs = database.get_all_requests(status_filter="Pending", actor_role=current_role())
        if reqs:
            df_r = pd.DataFrame(reqs)[
                ["request_id", "pet_name", "adopter_name", "adopter_phone", "request_date"]
            ].head(5)
            df_r.columns = ["Request ID", "Pet", "Adopter", "Phone", "Date"]
            st.dataframe(df_r, width="stretch", hide_index=True)
        else:
            st.caption("No pending requests awaiting review.")


def page_admin_add_pet():
    """Admin-only page to add a new pet with Photo, Special ID, Type, Breed, and Age."""
    if not require_role("admin"):
        return

    st.title("➕ Add a New Pet")
    st.caption(
        "Admin-Only Module • Upload a photo, set Type, Breed, Age, and an optional Special ID "
        "(leave blank to auto-generate by type, e.g. `DOG-1001`, `CAT-1001`)."
    )
    st.divider()
    show_flash_alerts()

    # Keep Pet Type and Photo Upload outside the form so users get instant live preview
    # and instant "Other" custom type input.
    top_c1, top_c2 = st.columns(2)
    with top_c1:
        species_choice = st.selectbox("Pet Type (Species) *", PET_TYPE_OPTIONS)
        custom_species = ""
        if species_choice == "Other":
            custom_species = st.text_input("Specify Custom Pet Type *", placeholder="e.g., Guinea Pig")
        preview_type = custom_species.strip() if species_choice == "Other" else species_choice
        prefix_hint = database.get_special_id_prefix(preview_type or "PET")
        st.caption(f"Auto Special ID format for this type: **`{prefix_hint}-1001`**")

    with top_c2:
        uploaded_photo = st.file_uploader(
            "Pet Photo (JPG, PNG, WEBP — max 5 MB)",
            type=["jpg", "jpeg", "png", "webp"],
            key="add_pet_photo",
        )
        if uploaded_photo is not None:
            st.image(uploaded_photo.getvalue(), caption="Photo Preview", width=220)

    with st.form("form_add_pet", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Pet Name *", placeholder="e.g., Bella, Milo, Rocky")
            breed = st.text_input("Breed *", placeholder="e.g., Golden Retriever, Persian")
        with c2:
            age_c1, age_c2 = st.columns(2)
            with age_c1:
                age = st.number_input("Age — Years *", min_value=0, max_value=50, value=0, step=1)
            with age_c2:
                age_months = st.number_input("Age — Months *", min_value=0, max_value=11, value=6, step=1)
            custom_pet_id = st.text_input(
                "Special ID (Optional)",
                placeholder=f"Leave blank for auto (e.g., {prefix_hint}-1001)",
                help="3–20 characters: letters, numbers, '-' or '_'. Must be unique.",
            )

        if st.form_submit_button("🐾 Save Pet Record", type="primary"):
            final_species = custom_species.strip() if species_choice == "Other" else species_choice
            photo_bytes = uploaded_photo.getvalue() if uploaded_photo is not None else None
            photo_mime = uploaded_photo.type if uploaded_photo is not None else None
            ok, msg, _ = database.add_pet(
                name,
                final_species,
                breed,
                age,
                actor_role=current_role(),
                age_months=age_months,
                custom_pet_id=custom_pet_id,
                photo_bytes=photo_bytes,
                photo_mime=photo_mime,
            )
            if ok:
                flash_and_rerun("success", msg)
            else:
                st.error(msg)


def page_admin_view_update_pets():
    """Admin-only page to view pet photo cards/table and edit details or photos."""
    if not require_role("admin"):
        return

    st.title("📋 View & Update Pets")
    st.caption("Admin-Only Module • Edit pet profiles, status, or photos.")
    st.divider()
    show_flash_alerts()

    status_filter = st.radio(
        "Filter by Status:", ["All", "Available", "Adopted"], horizontal=True
    )
    pets = database.get_all_pets(status_filter=status_filter)

    st.subheader(f"🐾 Registered Pets ({len(pets)})")
    if pets:
        card_tab, table_tab = st.tabs(["🖼️ Photo Cards", "📊 Table View"])
        with card_tab:
            render_pet_cards(pets, columns_per_row=3)
        with table_tab:
            df = pd.DataFrame(pets).copy()
            df["age_display"] = [
                database.format_pet_age(r.get("age"), r.get("age_months", 0)) for r in pets
            ]
            df = df[["pet_id", "name", "species", "breed", "age_display", "status", "created_at"]]
            df.columns = [
                "Special ID", "Name", "Type", "Breed", "Age", "Status", "Registered On"
            ]
            st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info(f"No pets found with status '{status_filter}'.")

    st.divider()
    st.subheader("✏️ Update Pet Details & Photo")
    all_pets = database.get_all_pets()
    if not all_pets:
        st.caption("No pets available to edit.")
        return

    pet_map = {
        f"{p['pet_id']} — {p['name']} ({p['species']}, {p['status']})": p["pet_id"]
        for p in all_pets
    }
    selected_label = st.selectbox("Select Pet to Update:", list(pet_map.keys()))
    pet_data = database.get_pet_by_id(pet_map[selected_label])

    if pet_data:
        img_c1, img_c2 = st.columns([1, 2])
        with img_c1:
            if pet_data.get("photo_data"):
                st.image(pet_data["photo_data"], caption=f"Current Photo ({pet_data['pet_id']})", width="stretch")
            else:
                st.info(f"{pet_emoji(pet_data['species'])} No photo yet")
        with img_c2:
            new_photo = st.file_uploader(
                "Upload New Photo to Replace (JPG, PNG, WEBP — max 5 MB)",
                type=["jpg", "jpeg", "png", "webp"],
                key=f"upd_photo_{pet_data['pet_id']}",
            )
            if new_photo is not None:
                st.image(new_photo.getvalue(), caption="New Photo Preview", width=180)
            remove_photo = st.checkbox(
                "Remove current photo",
                value=False,
                disabled=not bool(pet_data.get("photo_data")),
                key=f"rem_photo_{pet_data['pet_id']}",
            )

        with st.form("form_update_pet"):
            c1, c2 = st.columns(2)
            with c1:
                edit_name = st.text_input("Pet Name *", value=pet_data["name"])
                edit_species = st.text_input("Pet Type (Species) *", value=pet_data["species"])
                edit_breed = st.text_input("Breed *", value=pet_data["breed"])
            with c2:
                ea1, ea2 = st.columns(2)
                with ea1:
                    edit_age = st.number_input(
                        "Age — Years *", min_value=0, max_value=50, value=int(pet_data["age"]), step=1
                    )
                with ea2:
                    edit_age_months = st.number_input(
                        "Age — Months *",
                        min_value=0,
                        max_value=11,
                        value=int(pet_data.get("age_months") or 0),
                        step=1,
                    )
                status_idx = 0 if pet_data["status"] == "Available" else 1
                edit_status = st.selectbox(
                    "Status *", ["Available", "Adopted"], index=status_idx
                )

            if st.form_submit_button("💾 Update Pet", type="primary"):
                photo_bytes = new_photo.getvalue() if new_photo is not None else None
                photo_mime = new_photo.type if new_photo is not None else None
                ok, msg = database.update_pet(
                    pet_data["pet_id"],
                    edit_name,
                    edit_species,
                    edit_breed,
                    edit_age,
                    edit_status,
                    actor_role=current_role(),
                    age_months=edit_age_months,
                    photo_bytes=photo_bytes,
                    photo_mime=photo_mime,
                    remove_photo=remove_photo,
                )
                if ok:
                    flash_and_rerun("success", msg)
                else:
                    st.error(msg)


def page_admin_register_adopter():
    """Admin-only page to manually register adopters and inspect the directory."""
    if not require_role("admin"):
        return

    st.title("👤 Register Adopter")
    st.caption("Admin-Only Module • Add walk-in adopters or inspect all registered adopters.")
    st.divider()
    show_flash_alerts()

    with st.form("form_register_adopter", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            name = st.text_input("Full Name *", placeholder="e.g., Aarav Sharma")
        with c2:
            phone = st.text_input("Phone (10 digits) *", placeholder="9876543210")
        with c3:
            email = st.text_input("Email Address *", placeholder="aarav@example.com")

        if st.form_submit_button("📝 Register Adopter", type="primary"):
            ok, msg, _ = database.register_adopter(
                name, phone, email, actor_role=current_role()
            )
            if ok:
                flash_and_rerun("success", msg)
            else:
                st.error(msg)

    st.divider()
    adopters = database.get_all_adopters(actor_role=current_role())
    st.subheader(f"👥 Registered Adopters ({len(adopters)})")
    if adopters:
        df = pd.DataFrame(adopters)[["adopter_id", "name", "phone", "email", "created_at"]]
        df.columns = ["Adopter ID", "Name", "Phone", "Email", "Registered On"]
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("No adopters registered yet.")


def page_admin_submit_request():
    """Admin-only page to create an adoption request for any adopter."""
    if not require_role("admin"):
        return

    st.title("📝 Submit Adoption Request")
    st.caption("Admin Module • Submit a Pending adoption request on behalf of an adopter.")
    st.divider()
    show_flash_alerts()

    available_pets = database.get_all_pets(status_filter="Available")
    adopters = database.get_all_adopters(actor_role=current_role())

    if not available_pets:
        st.warning("No pets are currently Available. Add a pet first.")
        return
    if not adopters:
        st.warning("No adopters are registered. Register an adopter first.")
        return

    pet_map = {
        f"{p['pet_id']} — {p['name']} ({p['species']}, {p['breed']})": p["pet_id"]
        for p in available_pets
    }
    adopter_map = {
        f"{a['adopter_id']} — {a['name']} ({a['phone']})": a["adopter_id"]
        for a in adopters
    }

    with st.form("form_admin_request"):
        c1, c2 = st.columns(2)
        with c1:
            pet_label = st.selectbox("Select Available Pet *", list(pet_map.keys()))
        with c2:
            adopter_label = st.selectbox("Select Adopter *", list(adopter_map.keys()))

        if st.form_submit_button("🚀 Submit Request", type="primary"):
            ok, msg, _ = database.submit_adoption_request(
                pet_map[pet_label],
                adopter_map[adopter_label],
                actor_role=current_role(),
            )
            if ok:
                flash_and_rerun("success", msg)
            else:
                st.error(msg)


def page_admin_view_requests():
    """Admin-only table of all adoption requests joined with Pet and Adopter info."""
    if not require_role("admin"):
        return

    st.title("📑 View All Requests")
    st.divider()
    show_flash_alerts()

    status_filter = st.radio(
        "Filter by Request Status:",
        ["All", "Pending", "Approved", "Rejected"],
        horizontal=True,
    )
    requests = database.get_all_requests(status_filter=status_filter, actor_role=current_role())

    st.subheader(f"Applications ({len(requests)})")
    if requests:
        df = pd.DataFrame(requests)[[
            "request_id", "request_status", "pet_id", "pet_name", "species",
            "breed", "pet_status", "adopter_id", "adopter_name",
            "adopter_phone", "adopter_email", "request_date",
        ]]
        df.columns = [
            "Request ID", "Status", "Pet ID", "Pet Name", "Species",
            "Breed", "Pet Status", "Adopter ID", "Adopter Name",
            "Phone", "Email", "Submitted On",
        ]
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info(f"No requests found with status '{status_filter}'.")


def page_admin_staff_review():
    """Admin-only Approve / Reject review desk."""
    if not require_role("admin"):
        return

    st.title("⚖️ Staff Review (Approve / Reject)")
    st.caption("Admin-Only Module • Only the Administrator can approve or reject requests.")
    st.divider()
    show_flash_alerts()

    pending = database.get_all_requests(status_filter="Pending", actor_role=current_role())
    st.subheader(f"⏳ Pending Requests ({len(pending)})")

    if not pending:
        st.success("All adoption requests have been reviewed!")
    else:
        st.info(
            "**Approve:** marks the pet as Adopted and automatically rejects any other "
            "Pending requests for that pet.\n\n"
            "**Reject:** marks only this request as Rejected; the pet stays Available."
        )
        for req in pending:
            req_id = req["request_id"]
            with st.container(border=True):
                col_img, col_info, col_btn = st.columns([1, 2.5, 1])
                with col_img:
                    if req.get("pet_photo_data"):
                        st.image(req["pet_photo_data"], width="stretch")
                    else:
                        st.info(f"{pet_emoji(req.get('species'))} No photo")
                with col_info:
                    st.markdown(f"#### 📄 {req_id}")
                    st.write(
                        f"**Pet:** {req['pet_name']} (`{req['pet_id']}`) — "
                        f"{req['species']} ({req['breed']})\n\n"
                        f"**Adopter:** {req['adopter_name']} (`{req['adopter_id']}`) | "
                        f"Phone: {req['adopter_phone']} | Email: {req['adopter_email']}\n\n"
                        f"**Submitted On:** {req['request_date']}"
                    )
                with col_btn:
                    if st.button("✅ Approve", key=f"approve_{req_id}", type="primary", width="stretch"):
                        ok, msg = database.approve_request(req_id, actor_role=current_role())
                        flash_and_rerun("success" if ok else "error", msg)
                    if st.button("❌ Reject", key=f"reject_{req_id}", width="stretch"):
                        ok, msg = database.reject_request(req_id, actor_role=current_role())
                        flash_and_rerun("info" if ok else "error", msg)

    st.subheader("🔍 Review by Request ID")
    all_reqs = database.get_all_requests(actor_role=current_role())
    if all_reqs:
        req_id_pick = st.selectbox("Select Request ID:", [r["request_id"] for r in all_reqs])
        req_info = database.get_request_by_id(req_id_pick)
        if req_info:
            st.write(
                f"**ID:** `{req_info['request_id']}` | **Status:** `{req_info['request_status']}` | "
                f"**Pet:** {req_info['pet_name']} (`{req_info['pet_id']}`) | "
                f"**Adopter:** {req_info['adopter_name']}"
            )
            if req_info["request_status"] != "Pending":
                st.warning(
                    f"Request `{req_id_pick}` is already **{req_info['request_status']}**. "
                    "Only Pending requests can be reviewed."
                )
            else:
                b1, b2, _ = st.columns([1, 1, 3])
                with b1:
                    if st.button("Approve Selected", key=f"manual_app_{req_id_pick}", type="primary"):
                        ok, msg = database.approve_request(req_id_pick, actor_role=current_role())
                        flash_and_rerun("success" if ok else "error", msg)
                with b2:
                    if st.button("Reject Selected", key=f"manual_rej_{req_id_pick}"):
                        ok, msg = database.reject_request(req_id_pick, actor_role=current_role())
                        flash_and_rerun("info" if ok else "error", msg)


def page_admin_adoption_history():
    """Admin-only completed adoptions log with toggle for rejected decisions."""
    if not require_role("admin"):
        return

    st.title("📜 Adoption History")
    st.divider()

    metrics = database.get_kpi_metrics()
    c1, c2, c3 = st.columns(3)
    c1.metric("Completed Adoptions", metrics["adopted_pets"])
    c2.metric("Available Pets", metrics["available_pets"])
    c3.metric("Total Pets", metrics["total_pets"])

    st.divider()
    show_rejected = st.checkbox("Include Rejected Requests in History", value=False)
    history = database.get_adoption_history(
        include_rejected=show_rejected, actor_role=current_role()
    )

    label = "All Decisions (Approved & Rejected)" if show_rejected else "Completed Adoptions"
    st.subheader(f"{label} ({len(history)})")
    if history:
        df = pd.DataFrame(history)[[
            "request_id", "request_status", "pet_id", "pet_name", "species", "breed",
            "adopter_id", "adopter_name", "adopter_phone", "adopter_email", "decision_date",
        ]]
        df.columns = [
            "Request ID", "Outcome", "Pet ID", "Pet Name", "Species", "Breed",
            "Adopter ID", "Adopter Name", "Phone", "Email", "Date",
        ]
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("No records to display yet.")


def page_admin_users():
    """Admin-only directory of registered portal accounts (no password hashes)."""
    if not require_role("admin"):
        return

    st.title("🔐 Registered Accounts")
    st.caption("Admin-Only Module • View all User and Administrator accounts.")
    st.divider()

    users = database.get_all_users(actor_role=current_role())
    if users:
        df = pd.DataFrame(users)[
            ["user_id", "username", "full_name", "role", "adopter_id", "phone", "email", "created_at"]
        ]
        df.columns = [
            "User ID", "Username", "Full Name", "Role", "Adopter ID", "Phone", "Email", "Created On"
        ]
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("No accounts found.")


def page_admin_security():
    """
    Admin-only security center:
      - Tab 1: Change Password
      - Tab 2: Change My Username & Profile Info
      - Tab 3: Add New Admin & Manage Existing Admins
    """
    if not require_role("admin"):
        return

    user = current_user()
    st.title("🔐 Admin Security & Admins")
    st.caption(
        f"Signed in as **`{user['full_name']}`** (`@{user['username']}`) • "
        "Change your password, rename your username, or add additional Administrators."
    )
    st.divider()
    show_flash_alerts()

    pw_tab, profile_tab, admins_tab = st.tabs([
        "🔑 Change Password",
        "✏️ Change My Username",
        "➕ Add / Manage Admins",
    ])

    # --- TAB 1: CHANGE PASSWORD ---
    with pw_tab:
        st.subheader("Change My Admin Password")
        with st.form("form_change_admin_password", clear_on_submit=True):
            cur_pw = st.text_input(
                "Current Password *", type="password", placeholder="Enter current password"
            )
            new_pw = st.text_input(
                "New Password (min 6 characters) *", type="password", placeholder="Enter new password"
            )
            confirm_pw = st.text_input(
                "Confirm New Password *", type="password", placeholder="Re-enter new password"
            )

            if st.form_submit_button("🔒 Update Admin Password", type="primary"):
                ok, msg = database.change_password(user["user_id"], cur_pw, new_pw, confirm_pw)
                if ok:
                    flash_and_rerun("success", msg)
                else:
                    st.error(msg)

        st.info(
            "💡 **Live Hosting Tip:** On Streamlit Community Cloud, changes made here stay saved "
            "while the app runs. For a permanent password across cloud restarts/sleep, also set "
            "`SHELTER_ADMIN_PASSWORD` in **Manage app → ⋮ → Settings → Secrets**."
        )

    # --- TAB 2: CHANGE USERNAME & INFO ---
    with profile_tab:
        st.subheader("Change My Admin Username & Details")
        st.write(
            "Pick any unique username (3–20 characters: lowercase letters, numbers, or `_`). "
            "You will stay logged in right away and use the new username next time you sign in."
        )
        with st.form("form_update_admin_account"):
            c1, c2 = st.columns(2)
            with c1:
                edit_username = st.text_input(
                    "Admin Username *", value=user["username"], placeholder="e.g., nikita_admin"
                )
                edit_name = st.text_input("Full Name *", value=user["full_name"])
            with c2:
                edit_phone = st.text_input("Phone (10 digits) *", value=user["phone"])
                edit_email = st.text_input("Email Address *", value=user["email"])

            if st.form_submit_button("💾 Save Admin Username & Info", type="primary"):
                ok, msg, updated = database.update_admin_account(
                    user["user_id"],
                    edit_username,
                    edit_name,
                    edit_phone,
                    edit_email,
                    actor_role=current_role(),
                )
                if ok and updated:
                    st.session_state["auth_user"] = updated
                    flash_and_rerun("success", msg)
                else:
                    st.error(msg)

    # --- TAB 3: ADD / MANAGE MULTIPLE ADMINS ---
    with admins_tab:
        st.subheader("Add a New Administrator")
        st.write(
            "Grant full Admin Portal access (Add/Update Pets, Approve/Reject Requests, Manage Admins) "
            "to a teammate or teacher."
        )
        with st.form("form_create_admin", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                a_name = st.text_input("Full Name *", placeholder="e.g., Jatin Sharma")
                a_username = st.text_input("Username *", placeholder="e.g., jatin_admin")
                a_phone = st.text_input("Phone (10 digits) *", placeholder="9876543210")
            with c2:
                a_email = st.text_input("Email Address *", placeholder="jatin@example.com")
                a_pass = st.text_input(
                    "Password (min 6 chars) *", type="password", placeholder="Create password"
                )
                a_confirm = st.text_input(
                    "Confirm Password *", type="password", placeholder="Re-enter password"
                )

            if st.form_submit_button("➕ Create Admin Account", type="primary"):
                ok, msg, _ = database.create_admin_account(
                    a_username, a_name, a_phone, a_email, a_pass, a_confirm,
                    actor_role=current_role(),
                )
                if ok:
                    flash_and_rerun("success", msg)
                else:
                    st.error(msg)

        st.divider()
        admins = database.get_all_admins(actor_role=current_role())
        st.subheader(f"🛡️ Current Administrators ({len(admins)})")

        for adm in admins:
            is_self = adm["user_id"] == user["user_id"]
            with st.container(border=True):
                ac1, ac2 = st.columns([3, 1])
                with ac1:
                    badge = " *(You)*" if is_self else ""
                    st.markdown(f"**{adm['full_name']}** (`@{adm['username']}`){badge}")
                    st.caption(
                        f"ID: `{adm['user_id']}` • Phone: {adm['phone']} • "
                        f"Email: {adm['email']} • Created: {adm['created_at']}"
                    )
                with ac2:
                    if not is_self and len(admins) > 1:
                        if st.button(
                            "🗑️ Remove",
                            key=f"del_admin_{adm['user_id']}",
                            width="stretch",
                        ):
                            ok, msg = database.delete_admin_account(
                                adm["user_id"], user["user_id"], actor_role=current_role()
                            )
                            flash_and_rerun("success" if ok else "error", msg)
                    else:
                        st.caption("Protected" if is_self else "Last Admin")


# =============================================================================
# 5. USER (ADOPTER) PAGES — STRICTLY VIEW / SEARCH / OWN REQUESTS ONLY
# =============================================================================

def page_user_dashboard():
    """Personalized dashboard for logged-in Users / Adopters."""
    user = current_user()
    st.title(f"🐾 Welcome, {user['full_name']}!")
    st.caption(f"User Portal • Adopter ID: `{user['adopter_id']}`")
    st.divider()
    show_flash_alerts()

    stats = database.get_user_kpi_metrics(user.get("adopter_id"))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Available Pets", stats["available_pets"])
    c2.metric("Adopted Pets", stats["adopted_pets"])
    c3.metric("My Pending", stats["my_pending"])
    c4.metric("My Approved", stats["my_approved"])
    c5.metric("My Rejected", stats["my_rejected"])

    st.divider()
    st.info(
        "**How Adoption Works:** Browse available pets → Submit an adoption request → "
        "Wait for the Shelter **Admin** to review and approve your request."
    )

    st.subheader("🐶 Available Pets Waiting for a Home")
    available = database.get_all_pets(status_filter="Available")
    if available:
        render_pet_cards(available[:6], columns_per_row=3)
    else:
        st.caption("No pets are currently available for adoption. Check back soon!")


def page_user_browse_pets():
    """Read-only pet catalog for Users showing photos, Special ID, Type, Breed, and Age."""
    st.title("🐶 Browse Pets")
    st.caption("View-Only Catalog • Only Administrators can add or update pet records.")
    st.divider()

    status_filter = st.radio(
        "Filter by Status:", ["Available", "All", "Adopted"], horizontal=True
    )
    pets = database.get_all_pets(status_filter=status_filter)

    st.subheader(f"Pets Listed ({len(pets)})")
    if pets:
        card_tab, table_tab = st.tabs(["🖼️ Photo Cards", "📊 Table View"])
        with card_tab:
            render_pet_cards(pets, columns_per_row=3)
        with table_tab:
            df = pd.DataFrame(pets).copy()
            df["age_display"] = [
                database.format_pet_age(r.get("age"), r.get("age_months", 0)) for r in pets
            ]
            df = df[["pet_id", "name", "species", "breed", "age_display", "status"]]
            df.columns = ["Special ID", "Name", "Type", "Breed", "Age", "Status"]
            st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info(f"No pets found with status '{status_filter}'.")


def page_user_request_adoption():
    """Allows a logged-in User to request adoption for their own Adopter ID only."""
    user = current_user()
    adopter_id = user.get("adopter_id")

    st.title("📝 Request Adoption")
    st.caption(
        f"Submitting as **{user['full_name']}** (`{adopter_id}`). "
        "All requests remain **Pending** until approved by the Admin."
    )
    st.divider()
    show_flash_alerts()

    available_pets = database.get_all_pets(status_filter="Available")
    if not available_pets:
        st.warning("No pets are currently available for adoption.")
        return

    pet_map = {
        f"{p['pet_id']} — {p['name']} ({p['species']}, {p['breed']}, {database.format_pet_age(p.get('age'), p.get('age_months', 0))})": p
        for p in available_pets
    }

    selected_label = st.selectbox("Select an Available Pet *", list(pet_map.keys()))
    chosen_pet = pet_map[selected_label]

    with st.container(border=True):
        pc1, pc2 = st.columns([1, 2])
        with pc1:
            if chosen_pet.get("photo_data"):
                st.image(chosen_pet["photo_data"], width="stretch")
            else:
                st.info(f"{pet_emoji(chosen_pet['species'])} No photo uploaded yet")
        with pc2:
            st.markdown(f"### {pet_emoji(chosen_pet['species'])} {chosen_pet['name']}")
            st.write(f"**Special ID:** `{chosen_pet['pet_id']}`")
            st.write(f"**Type:** {chosen_pet['species']}")
            st.write(f"**Breed:** {chosen_pet['breed']}")
            st.write(f"**Age:** {database.format_pet_age(chosen_pet.get('age'), chosen_pet.get('age_months', 0))}")

    with st.form("form_user_adoption_request"):
        st.caption("Note: Duplicate pending requests for the same pet are automatically blocked.")
        if st.form_submit_button("🐾 Submit Adoption Request", type="primary"):
            ok, msg, _ = database.submit_adoption_request(
                chosen_pet["pet_id"],
                adopter_id,
                actor_role="user",
                actor_adopter_id=adopter_id,
            )
            if ok:
                flash_and_rerun("success", msg)
            else:
                st.error(msg)


def page_user_my_requests():
    """Displays only the logged-in User's requests and adoption outcomes."""
    user = current_user()
    st.title("📋 My Requests & History")
    st.caption(f"Showing applications linked to Adopter ID: `{user.get('adopter_id')}`")
    st.divider()

    status_filter = st.radio(
        "Filter My Requests:",
        ["All", "Pending", "Approved", "Rejected"],
        horizontal=True,
    )
    my_reqs = database.get_requests_for_adopter(
        user.get("adopter_id"), status_filter=status_filter
    )

    st.subheader(f"Applications ({len(my_reqs)})")
    if my_reqs:
        df = pd.DataFrame(my_reqs).copy()
        df["age_display"] = [
            database.format_pet_age(r.get("age"), r.get("age_months", 0)) for r in my_reqs
        ]
        df = df[[
            "request_id", "request_status", "pet_id", "pet_name",
            "species", "breed", "age_display", "pet_status", "request_date",
        ]]
        df.columns = [
            "Request ID", "Decision Status", "Special ID", "Pet Name",
            "Type", "Breed", "Age", "Pet Status", "Submitted On",
        ]
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("You have no adoption requests in this category yet.")


def page_user_profile():
    """Allows a logged-in User to view and update their contact details."""
    user = current_user()
    st.title("👤 My Profile")
    st.divider()
    show_flash_alerts()

    c1, c2 = st.columns(2)
    c1.metric("Username", user["username"])
    c2.metric("Adopter ID", user.get("adopter_id") or "N/A")

    st.subheader("Update Contact Details")
    with st.form("form_user_profile"):
        new_name = st.text_input("Full Name *", value=user["full_name"])
        new_phone = st.text_input("Phone Number (10 digits) *", value=user["phone"])
        new_email = st.text_input("Email Address *", value=user["email"])

        if st.form_submit_button("💾 Save Profile", type="primary"):
            ok, msg, updated = database.update_user_profile(
                user["user_id"], new_name, new_phone, new_email
            )
            if ok and updated:
                st.session_state["auth_user"] = updated
                flash_and_rerun("success", msg)
            else:
                st.error(msg)

    st.divider()
    st.subheader("🔐 Change Password")
    with st.form("form_user_change_password", clear_on_submit=True):
        cur_pw = st.text_input("Current Password *", type="password")
        new_pw = st.text_input("New Password (min 6 chars) *", type="password")
        confirm_pw = st.text_input("Confirm New Password *", type="password")
        if st.form_submit_button("🔒 Update Password"):
            ok, msg = database.change_password(user["user_id"], cur_pw, new_pw, confirm_pw)
            if ok:
                flash_and_rerun("success", msg)
            else:
                st.error(msg)


# =============================================================================
# 6. MAIN ROUTER
# =============================================================================

def main():
    user = current_user()

    # Show separate User / Admin Login Portals when signed out
    if not user:
        page_login_portals()
        return

    # Sidebar header & active session badge
    st.sidebar.title("🐾 PAWS • CARE • HOME")
    role_label = "🛡️ Administrator" if user["role"] == "admin" else "👤 User / Adopter"
    st.sidebar.success(f"**{user['full_name']}**\n\n{role_label} (`@{user['username']}`)")
    if user.get("adopter_id"):
        st.sidebar.caption(f"Adopter ID: `{user['adopter_id']}`")
    st.sidebar.divider()

    # Role-specific sidebar navigation
    if user["role"] == "admin":
        admin_menu = [
            "Dashboard",
            "Add a New Pet",
            "View & Update Pets",
            "Search Pets",
            "Register Adopter",
            "Submit Adoption Request",
            "View All Requests",
            "Staff Review (Approve/Reject)",
            "Adoption History",
            "Registered Accounts",
            "Admin Security & Admins",
        ]
        choice = st.sidebar.radio("Admin Menu:", admin_menu, key="nav_admin")
    else:
        user_menu = [
            "Dashboard",
            "Browse Pets",
            "Search Pets",
            "Request Adoption",
            "My Requests & History",
            "My Profile",
        ]
        choice = st.sidebar.radio("User Menu:", user_menu, key="nav_user")

    st.sidebar.divider()
    if st.sidebar.button("🚪 Logout", key="btn_logout", width="stretch"):
        logout_user()

    st.sidebar.divider()
    st.sidebar.caption(
        "**Submitted by:**\n- Nikita Bhutia (R56454)\n- Jatin Sharma (R55730)\n\n"
        "**Submitted to:** Atul Sir\n\n"
        "**Stack:** Python • Streamlit • SQLite3"
    )

    # Dispatch selected page with strict role separation
    if user["role"] == "admin":
        routes = {
            "Dashboard": page_admin_dashboard,
            "Add a New Pet": page_admin_add_pet,
            "View & Update Pets": page_admin_view_update_pets,
            "Search Pets": page_search_pets,
            "Register Adopter": page_admin_register_adopter,
            "Submit Adoption Request": page_admin_submit_request,
            "View All Requests": page_admin_view_requests,
            "Staff Review (Approve/Reject)": page_admin_staff_review,
            "Adoption History": page_admin_adoption_history,
            "Registered Accounts": page_admin_users,
            "Admin Security & Admins": page_admin_security,
        }
    else:
        routes = {
            "Dashboard": page_user_dashboard,
            "Browse Pets": page_user_browse_pets,
            "Search Pets": page_search_pets,
            "Request Adoption": page_user_request_adoption,
            "My Requests & History": page_user_my_requests,
            "My Profile": page_user_profile,
        }

    routes[choice]()


if __name__ == "__main__":
    main()
