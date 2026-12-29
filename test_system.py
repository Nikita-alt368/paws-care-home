"""
=============================================================================
AUTOMATED END-TO-END TEST SUITE
PAWS • CARE • HOME — Pet Adoption Shelter Management System
Uses an isolated temporary SQLite database so shelter.db is never modified.
=============================================================================
"""

import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import database


def run_tests():
    original_db = database.DB_PATH
    temp_dir = tempfile.TemporaryDirectory()
    database.DB_PATH = os.path.join(temp_dir.name, "test_shelter.db")

    try:
        print("========================================================")
        print("RUNNING TEST SUITE: Auth Portals, RBAC & Core Workflows")
        print("========================================================")

        # 1. Init DB & Default Admin
        database.init_db()
        assert os.path.exists(database.DB_PATH)
        ok, msg, admin = database.authenticate_user(
            database.DEFAULT_ADMIN_USERNAME,
            database.DEFAULT_ADMIN_PASSWORD,
            expected_role="admin",
        )
        assert ok and admin["role"] == "admin" and "password_hash" not in admin
        print("✓ Test 1: DB init & Admin Portal authentication passed.")

        # 2. Cross-portal login rejection & invalid password
        bad_pw, _, _ = database.authenticate_user("admin", "wrongpass", expected_role="admin")
        assert not bad_pw
        cross_admin, _, _ = database.authenticate_user("admin", "admin123", expected_role="user")
        assert not cross_admin
        print("✓ Test 2: Wrong password & Admin-in-User-Portal blocked.")

        # 3. Load Sample Demo Data (admin only)
        ok_demo, demo_msg = database.load_sample_demo_data(actor_role="admin")
        assert ok_demo, demo_msg
        ok_dup_demo, _ = database.load_sample_demo_data(actor_role="admin")
        assert not ok_dup_demo
        print("✓ Test 3: Demo data load & duplicate prevention passed.")

        # 4. Demo User login & cross-portal block
        u_ok, _, demo_user = database.authenticate_user("aarav", "user123", expected_role="user")
        assert u_ok and demo_user["adopter_id"] == "ADP-1001"
        u_cross, _, _ = database.authenticate_user("aarav", "user123", expected_role="admin")
        assert not u_cross
        print("✓ Test 4: Demo User Portal login & User-in-Admin-Portal blocked.")

        # 5. Public User Signup validation & atomic ADOPTER link
        ok_weak, _, _ = database.register_user_account(
            "riya", "Riya Verma", "9876500001", "riya@example.com", "123", "123"
        )
        assert not ok_weak
        ok_mismatch, _, _ = database.register_user_account(
            "riya", "Riya Verma", "9876500001", "riya@example.com", "pass123", "pass456"
        )
        assert not ok_mismatch
        ok_dup_u, _, _ = database.register_user_account(
            "aarav", "Dup Aarav", "9876500002", "dup@example.com", "pass123", "pass123"
        )
        assert not ok_dup_u
        ok_reg, _, new_user = database.register_user_account(
            "riya_v", "Riya Verma", "9876500001", "riya@example.com", "pass123", "pass123"
        )
        assert ok_reg and new_user["role"] == "user" and new_user["adopter_id"] == "ADP-1004"
        assert database.get_adopter_by_id("ADP-1004")["name"] == "Riya Verma"
        print("✓ Test 5: User signup validation & linked ADOPTER creation passed.")

        # 6. Profile update syncs USERS and ADOPTER
        ok_prof, _, updated_u = database.update_user_profile(
            new_user["user_id"], "Riya K. Verma", "9876509999", "riya.k@example.com"
        )
        assert ok_prof and updated_u["phone"] == "9876509999"
        assert database.get_adopter_by_id("ADP-1004")["email"] == "riya.k@example.com"
        print("✓ Test 6: User profile update synced to ADOPTER table.")

        # 7. Strict RBAC: Users blocked from all Admin operations
        assert not database.add_pet("HackPet", "Dog", "Mix", 1, actor_role="user")[0]
        assert not database.update_pet("PET-1001", "X", "Dog", "X", 1, "Adopted", actor_role="user")[0]
        assert not database.register_adopter("X", "9876543210", "x@x.com", actor_role="user")[0]
        assert not database.approve_request("REQ-1001", actor_role="user")[0]
        assert not database.reject_request("REQ-1001", actor_role="user")[0]
        assert not database.load_sample_demo_data(actor_role="user")[0]
        assert database.get_all_users(actor_role="user") == []
        assert database.get_all_requests(actor_role="user") == []
        assert database.get_all_adopters(actor_role="user") == []
        assert database.get_adoption_history(actor_role="user") == []
        # User cannot impersonate another adopter
        assert not database.submit_adoption_request(
            "PET-1003", "ADP-1002", actor_role="user", actor_adopter_id=new_user["adopter_id"]
        )[0]
        print("✓ Test 7: RBAC blocked User from all Admin-only actions & impersonation.")

        # 8. Admin Pet Add (type-based Special ID) / Update / Search
        assert not database.add_pet("Bad", "Dog", "Beagle", -2, actor_role="admin")[0]
        assert not database.add_pet("   ", "Dog", "Beagle", 2, actor_role="admin")[0]
        ok_p, _, new_pet_id = database.add_pet("Shadow", "Dog", "Husky", 2, actor_role="admin")
        assert ok_p and new_pet_id == "DOG-1001"
        assert database.update_pet(
            new_pet_id, "Shadow", "Dog", "Siberian Husky", 3, "Available", actor_role="admin"
        )[0]
        assert len(database.search_pets("husky")) == 1
        assert len(database.search_pets("NoSuchBreed999")) == 0
        print("✓ Test 8: Admin pet add (DOG-1001), validation, update & search passed.")

        # 9. User submits own request + duplicate block + competing request
        ok_r1, _, req1 = database.submit_adoption_request(
            new_pet_id,
            new_user["adopter_id"],
            actor_role="user",
            actor_adopter_id=new_user["adopter_id"],
        )
        assert ok_r1
        # Duplicate pending blocked
        assert not database.submit_adoption_request(
            new_pet_id,
            new_user["adopter_id"],
            actor_role="user",
            actor_adopter_id=new_user["adopter_id"],
        )[0]
        # Admin submits competing request for ADP-1001
        ok_r2, _, req2 = database.submit_adoption_request(
            new_pet_id, "ADP-1001", actor_role="admin"
        )
        assert ok_r2
        assert len(database.get_requests_for_adopter(new_user["adopter_id"])) == 1
        print("✓ Test 9: Request submission, duplicate blocking & user scoping passed.")

        # 10. Admin Approval auto-rejects competing request & blocks future requests
        ok_app, app_msg = database.approve_request(req1, actor_role="admin")
        assert ok_app and "1 competing pending request" in app_msg
        assert database.get_pet_by_id(new_pet_id)["status"] == "Adopted"
        assert database.get_request_by_id(req2)["request_status"] == "Rejected"
        assert not database.submit_adoption_request(new_pet_id, "ADP-1002", actor_role="admin")[0]
        assert not database.approve_request(req1, actor_role="admin")[0]
        assert not database.reject_request(req1, actor_role="admin")[0]
        print("✓ Test 10: Approval, auto-rejection & duplicate adoption prevention passed.")

        # 11. Admin Rejection keeps pet Available
        assert database.reject_request("REQ-1002", actor_role="admin")[0]
        assert database.get_request_by_id("REQ-1002")["request_status"] == "Rejected"
        assert database.get_pet_by_id("PET-1002")["status"] == "Available"
        print("✓ Test 11: Rejection keeps pet Available.")

        # 12. Security check: password_hash never returned by get_all_users
        all_users = database.get_all_users(actor_role="admin")
        assert len(all_users) == 3  # admin, aarav, riya_v
        assert all("password_hash" not in u for u in all_users)
        print("✓ Test 12: User listing never exposes password hashes.")

        # 13. Custom Special ID & Pet Photo Upload / Replace / Remove
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (1200, 900), color=(120, 180, 220)).save(buf, format="PNG")
        png_bytes = buf.getvalue()

        # Invalid custom ID & invalid photo MIME
        assert not database.add_pet("Bad", "Cat", "Indie", 1, actor_role="admin", custom_pet_id="a!")[0]
        assert not database.add_pet(
            "Bad", "Cat", "Indie", 1, actor_role="admin",
            photo_bytes=b"not-an-image", photo_mime="text/plain"
        )[0]
        ok_sp, _, sp_id = database.add_pet(
            "Snowy", "Cat", "Persian", 2, actor_role="admin",
            custom_pet_id="cat-vip-01", photo_bytes=png_bytes, photo_mime="image/png"
        )
        assert ok_sp and sp_id == "CAT-VIP-01"
        # Duplicate custom ID rejected
        assert not database.add_pet(
            "Dup", "Cat", "Siamese", 1, actor_role="admin", custom_pet_id="CAT-VIP-01"
        )[0]
        sp_pet = database.get_pet_by_id("CAT-VIP-01")
        assert sp_pet["photo_data"] is not None and sp_pet["photo_mime"] == "image/jpeg"
        # Remove photo
        assert database.update_pet(
            "CAT-VIP-01", "Snowy", "Cat", "Persian", 2, "Available",
            actor_role="admin", remove_photo=True
        )[0]
        assert database.get_pet_by_id("CAT-VIP-01")["photo_data"] is None
        print("✓ Test 13: Custom Special ID, photo optimize/store & remove passed.")

        # 14. Admin Change Password & Secret Rerun Preservation
        assert database.is_admin_using_default_password()
        assert database.set_admin_password("InitSecret!1", from_secret=True)
        assert not database.is_admin_using_default_password()
        assert not database.change_password(admin["user_id"], "wrong", "NewPass!2", "NewPass!2")[0]
        assert not database.change_password(admin["user_id"], "InitSecret!1", "short", "short")[0]
        assert not database.change_password(admin["user_id"], "InitSecret!1", "NewPass!2", "Diff!2")[0]
        assert database.change_password(admin["user_id"], "InitSecret!1", "NewPass!2", "NewPass!2")[0]
        # Same secret rerun MUST NOT overwrite UI password change
        assert database.set_admin_password("InitSecret!1", from_secret=True)
        assert database.authenticate_user("admin", "NewPass!2", expected_role="admin")[0]
        # A brand-new secret CAN still recover/override admin password
        assert database.set_admin_password("Recovered!3", from_secret=True)
        assert database.authenticate_user("admin", "Recovered!3", expected_role="admin")[0]
        print("✓ Test 14: Change Password & secret rerun preservation passed.")

        # 15. Legacy DB migration preserves existing PET/ADOPTER/REQUEST rows & adds photo_data
        legacy_path = os.path.join(temp_dir.name, "legacy.db")
        lc = sqlite3.connect(legacy_path)
        lc.execute("CREATE TABLE PET (pet_id TEXT PRIMARY KEY, name TEXT NOT NULL, species TEXT NOT NULL, breed TEXT NOT NULL, age INTEGER NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)")
        lc.execute("INSERT INTO PET VALUES ('PET-1001','LegacyDog','Dog','Indie',2,'Available','2026-01-01 00:00:00')")
        lc.commit()
        lc.close()
        database.DB_PATH = legacy_path
        database.init_db()
        migrated = database.get_pet_by_id("PET-1001")
        assert migrated["name"] == "LegacyDog" and "photo_data" in migrated
        assert database.authenticate_user("admin", "admin123", expected_role="admin")[0]
        print("✓ Test 15: Legacy DB migration preserved rows & added photo columns + USERS.")

        # 16. Rename Admin Username & Add / Remove Multiple Admins
        database.DB_PATH = os.path.join(temp_dir.name, "test_shelter.db")
        primary = database.authenticate_user("admin", "Recovered!3", expected_role="admin")[2]
        # RBAC blocks regular users from admin management
        assert not database.update_admin_account(primary["user_id"], "hack", "H", "9876543210", "h@x.com", actor_role="user")[0]
        assert not database.create_admin_account("hackadm", "H", "9876543210", "h@x.com", "pass123", "pass123", actor_role="user")[0]
        assert database.get_all_admins(actor_role="user") == []
        assert not database.delete_admin_account(primary["user_id"], "USR-9999", actor_role="user")[0]
        # Rename 'admin' -> 'nikita_admin'
        ok_ren, _, renamed = database.update_admin_account(
            primary["user_id"], "nikita_admin", "Nikita Bhutia", "9876543211", "nikita@example.com", actor_role="admin"
        )
        assert ok_ren and renamed["username"] == "nikita_admin"
        assert not database.authenticate_user("admin", "Recovered!3", expected_role="admin")[0]
        assert database.authenticate_user("nikita_admin", "Recovered!3", expected_role="admin")[0]
        # Re-running init_db must NOT recreate default 'admin'
        database.init_db()
        assert len(database.get_all_admins(actor_role="admin")) == 1
        # Secret recovery still finds renamed primary admin
        assert database.set_admin_password("NewSecret!4", from_secret=True)
        assert database.authenticate_user("nikita_admin", "NewSecret!4", expected_role="admin")[0]
        # Create second admin
        ok_a2, _, adm2 = database.create_admin_account(
            "jatin_admin", "Jatin Sharma", "9876543212", "jatin@example.com", "Jatin!123", "Jatin!123", actor_role="admin"
        )
        assert ok_a2 and adm2["role"] == "admin"
        assert len(database.get_all_admins(actor_role="admin")) == 2
        assert database.authenticate_user("jatin_admin", "Jatin!123", expected_role="admin")[0]
        assert not database.authenticate_user("jatin_admin", "Jatin!123", expected_role="user")[0]
        # Duplicate username blocked
        assert not database.create_admin_account(
            "nikita_admin", "Dup", "9876543213", "dup@example.com", "pass123", "pass123", actor_role="admin"
        )[0]
        # Cannot delete self; can delete second admin; cannot delete last admin
        assert not database.delete_admin_account(renamed["user_id"], renamed["user_id"], actor_role="admin")[0]
        assert database.delete_admin_account(adm2["user_id"], renamed["user_id"], actor_role="admin")[0]
        assert len(database.get_all_admins(actor_role="admin")) == 1
        assert not database.delete_admin_account(renamed["user_id"], "USR-OTHER", actor_role="admin")[0]
        print("✓ Test 16: Admin username rename, multiple admins, RBAC & delete guards passed.")

        # 17. Pet Age in Years & Months + format_pet_age()
        assert database.format_pet_age(0, 0) == "Less than 1 month"
        assert database.format_pet_age(0, 1) == "1 month"
        assert database.format_pet_age(0, 6) == "6 months"
        assert database.format_pet_age(1, 0) == "1 year"
        assert database.format_pet_age(2, 0) == "2 years"
        assert database.format_pet_age(1, 4) == "1 yr 4 mos"
        assert database.format_pet_age(2, 1) == "2 yrs 1 mo"
        assert not database.add_pet("BadMo", "Dog", "Pug", 0, actor_role="admin", age_months=12)[0]
        assert not database.add_pet("NegMo", "Dog", "Pug", 0, actor_role="admin", age_months=-1)[0]
        ok_pup, _, pup_id = database.add_pet("Puppy", "Dog", "Beagle", 0, actor_role="admin", age_months=5)
        assert ok_pup and database.get_pet_by_id(pup_id)["age_months"] == 5
        assert database.update_pet(pup_id, "Puppy", "Dog", "Beagle", 1, "Available", actor_role="admin", age_months=2)[0]
        pup = database.get_pet_by_id(pup_id)
        assert pup["age"] == 1 and pup["age_months"] == 2
        print("✓ Test 17: Pet age in years & months validation, storage & formatting passed.")

        print("\n========================================================")
        print("ALL 17 TEST SUITES PASSED SUCCESSFULLY! (100%)")
        print("========================================================")
    finally:
        database.DB_PATH = original_db
        temp_dir.cleanup()


if __name__ == "__main__":
    run_tests()
