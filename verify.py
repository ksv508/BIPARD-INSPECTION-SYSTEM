import os
import unittest
from datetime import datetime

# Import database functions to verify
from database import (
    DB_PATH, init_db, authenticate_user, create_inspection, 
    get_inspections, get_inspection_details, 
    update_inspection_status, get_dashboard_stats,
    get_inspectors_list, add_inspector, delete_inspector,
    get_buildings, add_building, delete_building,
    get_classrooms, add_classroom, delete_classroom
)

class TestBipardInspectionSystem(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        # Initialize database and seed users
        init_db()

    def test_database_creation(self):
        # Verify database file exists
        self.assertTrue(os.path.exists(DB_PATH), "Database file should exist.")

    def test_user_authentication(self):
        # Admin authentication test
        admin = authenticate_user("admin", "admin123")
        self.assertIsNotNone(admin, "Admin user should authenticate successfully.")
        self.assertEqual(admin["role"], "admin")
        self.assertEqual(admin["username"], "admin")

        # Inspector authentication test
        inspector = authenticate_user("inspector1", "inspect123")
        self.assertIsNotNone(inspector, "Inspector 1 should authenticate successfully.")
        self.assertEqual(inspector["role"], "inspector")

        # Invalid login test
        invalid = authenticate_user("admin", "wrongpassword")
        self.assertIsNone(invalid, "Authentication should fail with wrong password.")

    def test_inspection_creation_and_stats(self):
        inspector = authenticate_user("inspector1", "inspect123")
        
        # Define mock general details
        general_info = {
            "date": "2026-06-05",
            "building_location": "Academic block",
            "classroom_hall": "Classroom 5",
            "inspection_time": "10:30",
            "agency_name": "Gaya Agency Ltd"
        }
        
        # Define mock equipment details
        equipment_data = [
            {
                "equipment_name": "Digital Podium",
                "available_qty": 2,
                "working_qty": 1,
                "non_working_qty": 1,
                "remarks": "Podium touch sensor unresponsive",
                "corrective_action": "Replace USB controller board"
            },
            {
                "equipment_name": "Projector",
                "available_qty": 1,
                "working_qty": 1,
                "non_working_qty": 0,
                "remarks": "",
                "corrective_action": ""
            }
        ]
        
        # Define mock video conference details
        vc_data = [
            {
                "description": "VC Link Tested",
                "status": "Yes",
                "remarks": "Connected successfully"
            },
            {
                "description": "Audio Quality Checked",
                "status": "No",
                "remarks": "Echo issues detected"
            }
        ]
        
        # Insert report
        inspection_id = create_inspection(
            inspector_id=inspector["id"],
            inspector_name=inspector["fullname"],
            general_info=general_info,
            equipment_data=equipment_data,
            vc_data=vc_data
        )
        self.assertIsNotNone(inspection_id, "Inspection report insertion should return an ID.")
        
        # Verify listing
        inspections = get_inspections()
        self.assertGreater(len(inspections), 0, "Inspections list should not be empty.")
        
        # Verify details
        detail = get_inspection_details(inspection_id)
        self.assertIsNotNone(detail, "Should be able to fetch inspection details.")
        self.assertEqual(detail["building_location"], "Academic block")
        self.assertEqual(len(detail["equipment"]), 2)
        self.assertEqual(len(detail["vc_checklist"]), 2)
        
        # Verify statistics before update
        stats_before = get_dashboard_stats()
        self.assertGreaterEqual(stats_before["total"], 1)
        self.assertGreaterEqual(stats_before["active"], 1)
        
        # Verify update action
        update_inspection_status(inspection_id, "Closed", "Echo issue resolved by adjusting VC settings.")
        
        # Check details again
        detail_after = get_inspection_details(inspection_id)
        self.assertEqual(detail_after["status"], "Closed")
        self.assertEqual(detail_after["admin_reply"], "Echo issue resolved by adjusting VC settings.")
        
        # Verify statistics after update
        stats_after = get_dashboard_stats()
        self.assertGreaterEqual(stats_after["closed"], 1)

    def test_settings_management(self):
        # 1. Test Inspector accounts CRUD
        inspectors_count_before = len(get_inspectors_list())
        
        # Add inspector
        success = add_inspector("test_inspector", "testpass123", "Test Inspector Name")
        self.assertTrue(success, "Adding inspector should succeed.")
        
        # Verify listing count
        inspectors = get_inspectors_list()
        self.assertEqual(len(inspectors), inspectors_count_before + 1)
        new_inspector = next(i for i in inspectors if i["username"] == "test_inspector")
        self.assertEqual(new_inspector["fullname"], "Test Inspector Name")
        
        # Authenticate new inspector
        auth = authenticate_user("test_inspector", "testpass123")
        self.assertIsNotNone(auth, "New inspector should authenticate successfully.")
        
        # Add duplicate inspector (should fail)
        duplicate_success = add_inspector("test_inspector", "differentpass", "Another Name")
        self.assertFalse(duplicate_success, "Adding duplicate username inspector should fail.")
        
        # 2. Test Location CRUD (Buildings & Rooms)
        buildings_count_before = len(get_buildings())
        
        # Add building
        b_id = add_building("Test Building Alpha")
        self.assertIsNotNone(b_id, "Adding building should return an ID.")
        self.assertEqual(len(get_buildings()), buildings_count_before + 1)
        
        # Add duplicate building (should fail/return None)
        dup_b_id = add_building("Test Building Alpha")
        self.assertIsNone(dup_b_id, "Adding duplicate building should return None.")
        
        # Add classroom linked to building
        rooms_count_before = len(get_classrooms(b_id))
        add_classroom(b_id, "Test Room 99")
        self.assertEqual(len(get_classrooms(b_id)), rooms_count_before + 1)
        
        # Delete building (should cascade and delete classroom)
        rooms_total_before = len(get_classrooms())
        delete_building(b_id)
        
        # Verify building deleted
        self.assertEqual(len(get_buildings()), buildings_count_before)
        # Verify classroom deleted via cascade
        self.assertEqual(len(get_classrooms()), rooms_total_before - 1)
        
        # Delete inspector user
        delete_inspector(new_inspector["id"])
        self.assertEqual(len(get_inspectors_list()), inspectors_count_before)
        # Verify deleted inspector can no longer log in
        auth_deleted = authenticate_user("test_inspector", "testpass123")
        self.assertIsNone(auth_deleted, "Deleted inspector should not authenticate.")

if __name__ == "__main__":
    unittest.main()
