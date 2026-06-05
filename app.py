from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
import os
import csv
import io
from datetime import datetime

# Import database methods
from database import (
    init_db, authenticate_user, create_inspection, 
    get_inspections, get_inspection_details, 
    update_inspection_status, get_dashboard_stats, get_all_inspectors,
    get_buildings, get_classrooms, add_building, delete_building,
    add_classroom, delete_classroom, get_inspectors_list, add_inspector,
    delete_inspector, change_inspector_password, change_admin_password,
    get_agencies, add_agency, delete_agency, update_admin_profile
)

app = Flask(__name__)
app.secret_key = "bipard_super_secret_key_gaya_993"

# Standard items configuration
EQUIPMENT_LIST = [
    "Digital Podium",
    "Digital Board",
    "Computer/CPU",
    "Monitor",
    "Keyboard",
    "Mouse",
    "Hand Microphone",
    "Collar Microphone",
    "Speaker System",
    "Projector",
    "VC Camera",
    "Display Unit/TV",
    "Internet Connectivity",
    "UPS/Power Backup",
    "Other Equipment"
]

VC_CHECKLIST = [
    "VC Link Tested",
    "Audio Quality Checked",
    "Video Quality Checked",
    "Camera Working",
    "Microphone Working",
    "Internet Stable",
    "VC Successfully Connected"
]

@app.before_request
def setup_database():
    # Ensure database schema is up to date for existing installations.
    # This allows older databases to gain the new agencies table and user agency fields.
    init_db()

@app.route("/")
def home():
    if "user" not in session:
        return redirect(url_for("login"))
    
    role = session["user"]["role"]
    if role == "admin":
        return redirect(url_for("admin_dashboard"))
    else:
        return redirect(url_for("inspector_dashboard"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        try:
            user = authenticate_user(username, password)
        except sqlite3.ProgrammingError as e:
            print(f"[ERROR] login database error: {e}")
            flash("Database schema is not ready. Please restart the app or contact support.", "error")
            return redirect(url_for("login"))
        except Exception as e:
            print(f"[ERROR] login failed: {e}")
            flash("An unexpected error occurred during login.", "error")
            return redirect(url_for("login"))

        if user:
            session["user"] = user
            flash("Logged in successfully!", "success")
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password.", "error")
            return redirect(url_for("login"))
            
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

# --- Inspector Portal Routes ---

@app.route("/inspector")
def inspector_dashboard():
    if "user" not in session or session["user"]["role"] != "inspector":
        flash("Unauthorized access. Please login as Inspector.", "error")
        return redirect(url_for("login"))
        
    inspector_name = session["user"]["fullname"]
    inspections = get_inspections(inspector_name=inspector_name)
    total_reports = len(inspections)
    closed_reports = sum(1 for item in inspections if item.get("status") == "Closed")
    active_reports = sum(1 for item in inspections if item.get("status") != "Closed")
    latest_reports = inspections[:5]

    return render_template(
        "inspector_dashboard.html",
        total_reports=total_reports,
        closed_reports=closed_reports,
        active_reports=active_reports,
        latest_reports=latest_reports
    )

@app.route("/inspector/report")
def inspector_report():
    if "user" not in session or session["user"]["role"] != "inspector":
        flash("Unauthorized access. Please login as Inspector.", "error")
        return redirect(url_for("login"))

    buildings = get_buildings()
    classrooms = get_classrooms()
    return render_template(
        "inspector.html", 
        equipment_list=EQUIPMENT_LIST, 
        vc_checklist=VC_CHECKLIST,
        buildings=buildings,
        classrooms=classrooms
    )

@app.route("/inspector/submit", methods=["POST"])
def submit_inspection():
    if "user" not in session or session["user"]["role"] != "inspector":
        flash("Session expired or unauthorized.", "error")
        return redirect(url_for("login"))
        
    try:
        # 1. Parse General Metadata Info
        agency_name = session["user"].get("agency_name") or request.form.get("agency_name")
        if not agency_name:
            raise ValueError("Agency name is required for report submission.")

        general_info = {
            "date": request.form.get("date"),
            "building_location": request.form.get("building_location"),
            "classroom_hall": request.form.get("classroom_hall"),
            "inspection_time": request.form.get("inspection_time"),
            "agency_name": agency_name
        }
        
        # 2. Parse Electronics Equipment Report (15 items)
        equipment_data = []
        for i in range(len(EQUIPMENT_LIST)):
            name = request.form.get(f"eq_name_{i}")
            avail = int(request.form.get(f"eq_avail_{i}", 0))
            work = int(request.form.get(f"eq_work_{i}", 0))
            nonwork = int(request.form.get(f"eq_nonwork_{i}", 0))
            remarks = request.form.get(f"eq_remarks_{i}", "").strip()
            corrective = request.form.get(f"eq_corrective_{i}", "").strip()
            
            equipment_data.append({
                "equipment_name": name,
                "available_qty": avail,
                "working_qty": work,
                "non_working_qty": nonwork,
                "remarks": remarks,
                "corrective_action": corrective
            })
            
        # 3. Parse Video Conference Checklist (7 items)
        vc_data = []
        for i in range(len(VC_CHECKLIST)):
            desc = request.form.get(f"vc_desc_{i}")
            status = "Yes" if request.form.get(f"vc_status_{i}") == "Yes" else "No"
            remarks = request.form.get(f"vc_remarks_{i}", "").strip()
            
            vc_data.append({
                "description": desc,
                "status": status,
                "remarks": remarks
            })
            
        # Save to DB
        create_inspection(
            inspector_id=session["user"]["id"],
            inspector_name=session["user"]["fullname"],
            general_info=general_info,
            equipment_data=equipment_data,
            vc_data=vc_data
        )
        
        flash("Daily inspection report submitted successfully!", "success")
    except Exception as e:
        flash(f"Error submitting report: {str(e)}", "error")
        
    return redirect(url_for("inspector_dashboard"))

# --- Admin Portal Routes ---

@app.route("/admin")
def admin_root():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access. Please login as Admin.", "error")
        return redirect(url_for("login"))
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/dashboard")
def admin_dashboard():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access. Please login as Admin.", "error")
        return redirect(url_for("login"))
        
    stats = get_dashboard_stats()
    chart_trends = stats["trends"]
    if not chart_trends:
        chart_trends = [{"date": datetime.now().strftime("%Y-%m-%d"), "total_inspections": 0, "closed_inspections": 0, "active_inspections": 0}]
        
    return render_template(
        "admin_dashboard.html",
        stats=stats,
        chart_trends=chart_trends,
        active_page="dashboard"
    )

@app.route("/admin/reports")
def admin_reports():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access. Please login as Admin.", "error")
        return redirect(url_for("login"))
        
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    inspector_name = request.args.get("inspector_name", "").strip()
    
    inspections = get_inspections(
        date_from=date_from or None, 
        date_to=date_to or None, 
        inspector_name=inspector_name or None
    )
    inspectors_list = get_all_inspectors()
    
    return render_template(
        "admin_reports.html",
        inspections=inspections,
        inspectors_list=inspectors_list,
        filters={
            "date_from": date_from,
            "date_to": date_to,
            "inspector_name": inspector_name
        },
        active_page="reports"
    )

@app.route("/admin/inspection/<int:inspection_id>")
def admin_inspection_detail(inspection_id):
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))
        
    inspection = get_inspection_details(inspection_id)
    if not inspection:
        flash("Inspection report not found.", "error")
        return redirect(url_for("admin_reports"))
        
    return render_template("admin_detail.html", inspection=inspection, active_page="reports")

@app.route("/admin/action/<int:inspection_id>", methods=["POST"])
def admin_action(inspection_id):
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))
        
    status = request.form.get("status", "Active")
    admin_reply = request.form.get("admin_reply", "").strip()
    
    update_inspection_status(inspection_id, status, admin_reply)
    flash("Action status and comments updated successfully!", "success")
    return redirect(url_for("admin_inspection_detail", inspection_id=inspection_id))

# --- Admin Settings Management Routes ---

@app.route("/admin/settings/locations")
def admin_locations():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))
        
    buildings = get_buildings()
    classrooms = get_classrooms()
    return render_template(
        "admin_locations.html", 
        buildings=buildings, 
        classrooms=classrooms,
        active_page="locations"
    )

@app.route("/admin/settings/locations/building/add", methods=["POST"])
def admin_add_building():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    name = request.form.get("building_name", "").strip()
    if name:
        res = add_building(name)
        if res:
            flash(f"Building '{name}' added successfully.", "success")
        else:
            flash(f"Building '{name}' already exists.", "error")
    return redirect(url_for("admin_locations"))

@app.route("/admin/settings/locations/building/delete/<int:id>", methods=["POST"])
def admin_delete_building(id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    delete_building(id)
    flash("Building and all its linked rooms deleted successfully.", "success")
    return redirect(url_for("admin_locations"))

@app.route("/admin/settings/locations/classroom/add", methods=["POST"])
def admin_add_classroom():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    building_id = request.form.get("building_id")
    name = request.form.get("classroom_name", "").strip()
    if building_id and name:
        add_classroom(int(building_id), name)
        flash(f"Room '{name}' linked successfully.", "success")
    return redirect(url_for("admin_locations"))

@app.route("/admin/settings/locations/classroom/delete/<int:id>", methods=["POST"])
def admin_delete_classroom(id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    delete_classroom(id)
    flash("Room deleted successfully.", "success")
    return redirect(url_for("admin_locations"))

@app.route("/admin/settings/inspectors")
def admin_inspectors():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))
        
    inspectors = get_inspectors_list()
    agencies = get_agencies()
    return render_template(
        "admin_inspectors.html", 
        inspectors=inspectors,
        agencies=agencies,
        active_page="inspectors"
    )

@app.route("/admin/settings/inspectors/add", methods=["POST"])
def admin_add_inspector():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    username = request.form.get("username", "").strip()
    fullname = request.form.get("fullname", "").strip()
    password = request.form.get("password", "").strip()
    agency_id = request.form.get("agency_id")
    
    if not agency_id:
        flash("Please choose an agency for this inspector.", "error")
        return redirect(url_for("admin_inspectors"))

    try:
        agency_id = int(agency_id)
    except ValueError:
        agency_id = None

    if username and fullname and password and agency_id:
        success = add_inspector(username, password, fullname, agency_id)
        if success:
            flash(f"Inspector account '{fullname}' created successfully under the selected agency.", "success")
        else:
            flash(f"Username '{username}' already exists or invalid agency selected.", "error")
    return redirect(url_for("admin_inspectors"))

@app.route("/admin/settings/inspectors/delete/<int:id>", methods=["POST"])
def admin_delete_inspector(id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
    try:
        inspectors = get_inspectors_list()
        if not any(inspector['id'] == id for inspector in inspectors):
            flash("Inspector account not found.", "error")
            return redirect(url_for("admin_inspectors"))

        deleted = delete_inspector(id)
        if deleted:
            flash("Inspector account deleted successfully.", "success")
        else:
            flash("Failed to delete inspector. See server log for details.", "error")
    except Exception as e:
        print(f"[ERROR] admin_delete_inspector failed for id={id}: {e}")
        flash(f"Failed to delete inspector: {type(e).__name__}", "error")

    return redirect(url_for("admin_inspectors"))


@app.route("/admin/settings/inspectors/change-password/<int:id>", methods=["POST"])
def admin_change_inspector_password(id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    new_password = request.form.get("new_password", "").strip()
    if not new_password:
        flash("Please provide a new password.", "error")
        return redirect(url_for("admin_inspectors"))

    try:
        success = change_inspector_password(id, new_password)
        if success:
            flash("Inspector password updated successfully.", "success")
        else:
            flash("Failed to update inspector password. See server log for details.", "error")
    except Exception as e:
        print(f"[ERROR] admin_change_inspector_password failed for id={id}: {e}")
        flash(f"Failed to update inspector password: {type(e).__name__}", "error")
    return redirect(url_for("admin_inspectors"))


@app.route("/admin/settings/change-admin-password", methods=["POST"])
def admin_change_admin_password():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    new_password = request.form.get("admin_new_password", "").strip()
    if not new_password:
        flash("Please provide a new admin password.", "error")
        return redirect(url_for("admin_inspectors"))

    try:
        success = change_admin_password(session["user"]["id"], new_password)
        if success:
            flash("Admin password updated successfully.", "success")
        else:
            flash("Failed to update admin password. See server log for details.", "error")
    except Exception as e:
        print(f"[ERROR] admin_change_admin_password failed for user_id={session['user']['id']}: {e}")
        flash(f"Failed to update admin password: {type(e).__name__}", "error")
    return redirect(url_for("admin_account"))

@app.route("/admin/settings/agencies")
def admin_agencies():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))

    agencies = get_agencies()
    return render_template("admin_agencies.html", agencies=agencies, active_page="agencies")


@app.route("/admin/settings/agencies/add", methods=["POST"])
def admin_add_agency():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    name = request.form.get("agency_name", "").strip()
    if name:
        if add_agency(name):
            flash(f"Agency '{name}' added successfully.", "success")
        else:
            flash(f"Agency '{name}' already exists.", "error")
    else:
        flash("Please provide an agency name.", "error")
    return redirect(url_for("admin_agencies"))


@app.route("/admin/settings/agencies/delete/<int:id>", methods=["POST"])
def admin_delete_agency(id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    if delete_agency(id):
        flash("Agency deleted successfully.", "success")
    else:
        flash("Unable to delete agency. It may still be referenced by inspectors.", "error")
    return redirect(url_for("admin_agencies"))


@app.route("/admin/settings/account")
def admin_account():
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))

    return render_template("admin_account.html", admin_user=session["user"], active_page="account")


@app.route("/admin/settings/account/update", methods=["POST"])
def admin_update_account():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    fullname = request.form.get("fullname", "").strip()
    if not fullname:
        flash("Please provide a display name.", "error")
        return redirect(url_for("admin_account"))

    if update_admin_profile(session["user"]["id"], fullname):
        session["user"]["fullname"] = fullname
        flash("Admin profile updated successfully.", "success")
    else:
        flash("Failed to update admin profile.", "error")
    return redirect(url_for("admin_account"))


@app.route("/admin/inspection/<int:inspection_id>/download")
def admin_inspection_download(inspection_id):
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401

    details = get_inspection_details(inspection_id)
    if not details:
        flash("Inspection report not found.", "error")
        return redirect(url_for("admin_reports"))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Field", "Value"])
    writer.writerow(["Inspection ID", details["id"]])
    writer.writerow(["Date", details["date"]])
    writer.writerow(["Time", details["inspection_time"]])
    writer.writerow(["Building/Location", details["building_location"]])
    writer.writerow(["Classroom/Hall", details["classroom_hall"]])
    writer.writerow(["Inspector Name", details["inspector_name"]])
    writer.writerow(["Agency Name", details["agency_name"]])
    writer.writerow(["Status", details["status"]])
    writer.writerow(["Admin Reply", details["admin_reply"] or ""])
    writer.writerow([])
    writer.writerow(["Category", "Item Description", "Available Qty / Status", "Working Qty", "Non-Working Qty", "Remarks", "Corrective Action"])

    for eq in details["equipment"]:
        writer.writerow([
            "Equipment", eq["equipment_name"], eq["available_qty"], eq["working_qty"], eq["non_working_qty"], eq["remarks"] or "", eq["corrective_action"] or ""
        ])
    for vc in details["vc_checklist"]:
        writer.writerow([
            "Video Conference", vc["description"], vc["status"], "", "", vc["remarks"] or "", ""
        ])

    csv_bytes = "\ufeff" + output.getvalue()
    filename = f"bipard_inspection_{details['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        csv_bytes,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.route("/admin/inspection/<int:inspection_id>/print")
def admin_inspection_print(inspection_id):
    if "user" not in session or session["user"]["role"] != "admin":
        flash("Unauthorized access.", "error")
        return redirect(url_for("login"))

    inspection = get_inspection_details(inspection_id)
    if not inspection:
        flash("Inspection report not found.", "error")
        return redirect(url_for("admin_reports"))

    return render_template("admin_detail.html", inspection=inspection, active_page="reports", print_mode=True)


@app.route("/admin/export")
def export_csv():
    if "user" not in session or session["user"]["role"] != "admin":
        return "Unauthorized", 401
        
    # Get filters
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    inspector_name = request.args.get("inspector_name", "").strip()
    
    inspections = get_inspections(
        date_from=date_from or None, 
        date_to=date_to or None, 
        inspector_name=inspector_name or None
    )
    
    # Generate CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        "Inspection ID", "Date", "Time", "Building/Location", "Classroom/Hall", 
        "Inspector Name", "Agency Name", "Ticket Status", "Admin Reply",
        "Category", "Item Description", "Available Qty / Status", "Working Qty", "Non-Working Qty", "Remarks", "Corrective Action"
    ])
    
    for inspection in inspections:
        details = get_inspection_details(inspection["id"])
        if not details:
            continue
            
        # Write Equipment items
        for eq in details["equipment"]:
            writer.writerow([
                details["id"], details["date"], details["inspection_time"], details["building_location"], details["classroom_hall"],
                details["inspector_name"], details["agency_name"], details["status"], details["admin_reply"] or "",
                "Equipment", eq["equipment_name"], eq["available_qty"], eq["working_qty"], eq["non_working_qty"],
                eq["remarks"] or "", eq["corrective_action"] or ""
            ])
            
        # Write VC checklist items
        for vc in details["vc_checklist"]:
            writer.writerow([
                details["id"], details["date"], details["inspection_time"], details["building_location"], details["classroom_hall"],
                details["inspector_name"], details["agency_name"], details["status"], details["admin_reply"] or "",
                "Video Conference", vc["description"], vc["status"], "", "",
                vc["remarks"] or "", ""
            ])
            
    # UTF-8 BOM encoding for direct opening in Microsoft Excel
    csv_bytes = "\ufeff" + output.getvalue()
    
    filename = f"bipard_inspection_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        csv_bytes,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
