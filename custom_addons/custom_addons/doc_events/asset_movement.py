import json

import frappe
from custom_addons.custom_addons.override.asset import get_asset_department
from frappe.utils import cstr, getdate, today


def _latest_movement_project(asset):
    """Target project of the asset's latest submitted movement that sets one, else None."""
    result = frappe.db.sql(
        """
        SELECT ami.custom_target_project
        FROM `tabAsset Movement Item` ami
        JOIN `tabAsset Movement` am ON am.name = ami.parent
        WHERE ami.asset = %s AND am.docstatus = 1
            AND IFNULL(ami.custom_target_project, '') != ''
        ORDER BY am.transaction_date DESC, am.creation DESC
        LIMIT 1
        """,
        asset,
    )
    return result[0][0] if result else None


def _get_latest_movement(asset):
    """Latest submitted Asset Movement for this asset, from any reference."""
    result = frappe.db.sql(
        """
        SELECT am.name, am.transaction_date
        FROM `tabAsset Movement` am
        INNER JOIN `tabAsset Movement Item` ami ON ami.parent = am.name
        WHERE am.docstatus = 1 AND ami.asset = %s
        ORDER BY am.transaction_date DESC, am.creation DESC
        LIMIT 1
        """,
        asset,
        as_dict=True,
    )
    return result[0] if result else None

def _rows_needing_movement(doc):
    """Assignment rows that are new (or edited, with no live movement) and have a
    project or location."""
    previous_doc = doc.get_doc_before_save()
    previous_rows = {
        r.name: r
        for r in (previous_doc.get("custom_asset_assignment") if previous_doc else None) or []
    }

    rows = []
    for row in doc.get("custom_asset_assignment") or []:
        if not (row.get("project") or row.get("location")):
            continue
        if _movement_is_active(row.get("custom_asset_movement")):
            continue

        old = previous_rows.get(row.name)
        if old and all(
            cstr(old.get(f)) == cstr(row.get(f)) for f in ("project", "location", "from_date")
        ):
            continue

        rows.append(row)
    return rows

def validate_single_new_assignment_row(doc, method=None):
    """IT Asset Management validate: one new assignment row per save, and its
    from_date cannot be earlier than the asset's last movement."""
    previous_doc = doc.get_doc_before_save()
    old_names = {
        r.name
        for r in (previous_doc.get("custom_asset_assignment") if previous_doc else None) or []
    }

    new_rows = [
        r for r in doc.get("custom_asset_assignment") or []
        if r.name not in old_names
    ]

    if len(new_rows) > 1:
        frappe.throw(
            "Please add only one Asset Assignment row at a time. "
            f"You added {len(new_rows)} rows (#{', #'.join(str(r.idx) for r in new_rows)}). "
            "Save after each row."
        )

    if not new_rows or not doc.asset:
        return

    row = new_rows[0]
    if not row.get("from_date"):
        return

    last = _get_latest_movement(doc.asset)
    if last and getdate(row.from_date) < getdate(last.transaction_date):
        frappe.throw(
            f"Row {row.idx}: From Date {getdate(row.from_date)} cannot be before the last "
            f"Asset Movement {last.name} ({getdate(last.transaction_date)}) of this asset."
        )


def _create_assignment_row_movements(doc):
    """On adding a new assignment row: compare the row's project/location with the
    asset's, create the Asset Movement dated with the row's from_date and link it,
    then copy the row's project/location to the parent."""
    previous_doc = doc.get_doc_before_save()
    old_names = {
        r.name
        for r in (previous_doc.get("custom_asset_assignment") if previous_doc else None) or []
    }

    new_rows = [
        r for r in doc.get("custom_asset_assignment") or []
        if r.name not in old_names
    ]
    if not new_rows:
        return

    row = new_rows[0]  # validate guarantees only one
    project = row.get("project")
    location = row.get("location")

    if project or location:
        movement_name = _create_asset_transfer(
            doc, doc.asset, project,
            row.get("department") or doc.get("department"),
            submit=True,
            target_location=location,
            transaction_date=row.get("from_date"),
        )

        if movement_name:
            frappe.db.set_value(
                row.doctype, row.name, "custom_asset_movement", movement_name,
                update_modified=False,
            )
            row.custom_asset_movement = movement_name

    for fieldname, value in (("project", project), ("location", location)):
        if value:
            doc.set(fieldname, value)
            frappe.db.set_value(
                doc.doctype, doc.name, fieldname, value, update_modified=False
            )

def set_target_project(doc, method=None):
    if doc.purpose == "Receipt":
        for row in doc.assets:
            if row.asset and not row.custom_target_project:
                row.custom_target_project = frappe.db.get_value("Asset", row.asset, "custom_project")
    for row in doc.assets:
        if row.asset and not row.department:
            row.department = frappe.db.get_value("Asset", row.asset, "department")

def update_asset_project(doc, method=None):
    """Asset Movement on_submit / on_cancel: refresh the asset's project, department
    and location from its latest submitted movement."""
    for row in doc.assets:
        if not row.asset:
            continue

        project = _latest_movement_project(row.asset)
        if project is None and method == "on_cancel" and doc.purpose == "Transfer":
            # no other movement sets a project: go back to the project before this move,
            # which clears it when this move was the asset's first project assignment
            project = row.custom_source_project or None
            frappe.db.set_value("Asset", row.asset, "custom_project", project, update_modified=False)
        elif project:
            frappe.db.set_value("Asset", row.asset, "custom_project", project, update_modified=False)

        department = get_asset_department(row.asset)
        if department:
            frappe.db.set_value("Asset", row.asset, "department", department, update_modified=False)

        location = frappe.db.sql(
            """
            SELECT ami.target_location
            FROM `tabAsset Movement Item` ami
            JOIN `tabAsset Movement` am ON ami.parent = am.name
            WHERE ami.asset = %s AND am.docstatus = 1
                AND IFNULL(ami.target_location, '') != ''
            ORDER BY am.transaction_date DESC, am.creation DESC
            LIMIT 1
            """,
            row.asset,
        )
        if location:
            frappe.db.set_value("Asset", row.asset, "location", location[0][0], update_modified=False)


ASSIGNMENT_CHILD_DOCTYPE = "IT Asset Assigned User2"

LOCKED_ROW_FIELDS = [
    "assigned_user", "department", "designation", "project",
    "location", "from_date", "to_date", "custom_asset_movement",
]


def _movement_is_active(movement_name):
    """True if the Asset Movement exists and is not cancelled."""
    if not movement_name:
        return False
    docstatus = frappe.db.get_value("Asset Movement", movement_name, "docstatus")
    return docstatus is not None and docstatus != 2


def validate_locked_assignment_rows(doc, method=None):
    """Block edits and deletes on rows linked to a non-cancelled Asset Movement."""
    previous_doc = doc.get_doc_before_save()
    if not previous_doc:
        return

    current_rows = {row.name: row for row in doc.get("custom_asset_assignment") or []}

    for old in previous_doc.get("custom_asset_assignment") or []:
        if not _movement_is_active(old.custom_asset_movement):
            continue

        new = current_rows.get(old.name)
        if not new:
            frappe.throw(
                f"Row {old.idx} is linked to Asset Movement {old.custom_asset_movement} "
                "and cannot be deleted. Cancel the movement first."
            )

        new.custom_asset_movement = old.custom_asset_movement

        for fieldname in LOCKED_ROW_FIELDS:
            if fieldname == "custom_asset_movement":
                continue
            if cstr(old.get(fieldname)) != cstr(new.get(fieldname)):
                frappe.throw(
                    f"Row {old.idx} is linked to Asset Movement {old.custom_asset_movement} "
                    "and cannot be edited. Cancel the movement first."
                )


def clear_assignment_link_on_cancel(doc, method=None):
    """Asset Movement on_cancel: unlink assignment rows so they become editable again,
    then reset each affected parent to its latest remaining active row."""
    rows = frappe.get_all(
        ASSIGNMENT_CHILD_DOCTYPE,
        filters={"custom_asset_movement": doc.name},
        fields=["name", "parent"],
    )
    parents = set()
    for r in rows:
        frappe.db.set_value(
            ASSIGNMENT_CHILD_DOCTYPE, r.name, "custom_asset_movement", None,
            update_modified=False,
        )
        parents.add(r.parent)

    for parent in parents:
        _sync_parent_from_latest_row(parent)


def _sync_parent_from_latest_row(parent_name):
    """Set the IT Asset Management project/location from its latest row that still
    has a non-cancelled movement."""
    remaining = frappe.get_all(
        ASSIGNMENT_CHILD_DOCTYPE,
        filters={"parent": parent_name, "parenttype": "IT Asset Management"},
        fields=["project", "location", "custom_asset_movement"],
        order_by="from_date desc, idx desc",
    )
    for r in remaining:
        if not _movement_is_active(r.custom_asset_movement):
            continue
        for fieldname in ("project", "location"):
            frappe.db.set_value(
                "IT Asset Management", parent_name, fieldname,
                r.get(fieldname) or None, update_modified=False,
            )
        return
def create_asset_movement(doc, method=None):
    """Create a project/location transfer after an asset-linked record changes."""
    if not doc.asset:
        return

    if doc.doctype == "IT Asset Management":
        _create_assignment_row_movements(doc)
        return

    previous_doc = doc.get_doc_before_save()
    project = doc.get("project")
    location = doc.get("location")

    if previous_doc and (
        previous_doc.get("project") == project
        and previous_doc.get("location") == location
    ):
        return

    if not project and not location and not previous_doc:
        return

    _create_asset_transfer(
        doc, doc.asset, project, doc.get("department"),
        initial_assignment=not previous_doc,
        target_location=location,
    )

def _get_active_movement(doc, asset, project=None, location=None):
    """Latest non-cancelled Transfer for this asset raised from this doc,
    matching the given target project and/or target location."""
    conditions = ""
    values = [doc.doctype, doc.name, asset]

    if project:
        conditions += " AND ami.custom_target_project = %s"
        values.append(project)
    if location:
        conditions += " AND ami.target_location = %s"
        values.append(location)

    if not conditions:
        return None

    result = frappe.db.sql(
        f"""
        SELECT am.name
        FROM `tabAsset Movement` am
        INNER JOIN `tabAsset Movement Item` ami ON ami.parent = am.name
        WHERE am.docstatus != 2
            AND am.purpose = 'Transfer'
            AND am.reference_doctype = %s
            AND am.reference_name = %s
            AND ami.asset = %s
            {conditions}
        ORDER BY am.creation DESC
        LIMIT 1
        """,
        tuple(values),
    )
    return result[0][0] if result else None

def _link_movements_to_assignment(doc):
    """For each assignment row without an active movement, link the active movement matching its project."""
    rows = doc.get("custom_asset_assignment") or []

    used = {
        r.get("custom_asset_movement")
        for r in rows
        if _movement_is_active(r.get("custom_asset_movement"))
    }

    for row in rows:
        if not (row.get("project") or row.get("location")):
            continue
        if _movement_is_active(row.get("custom_asset_movement")):
            continue

        movement_name = _get_active_movement(
            doc, doc.asset, row.get("project"), row.get("location")
        )
        if not movement_name or movement_name in used:
            continue

        frappe.db.set_value(
            row.doctype, row.name, "custom_asset_movement", movement_name,
            update_modified=False,
        )
        row.custom_asset_movement = movement_name
        used.add(movement_name)


def create_asset_movement_on_submit(doc, method=None):
    """Driver History on_submit: create and submit a project transfer, then link it on the record."""
    frappe.db.set_value(
        doc.doctype, doc.name, "custom_asset_movement", None, update_modified=False
    )
    doc.custom_asset_movement = None


    location = doc.get("location")
    if not doc.asset or not (doc.project or location):
        return

    movement_name = _create_asset_transfer(
        doc, doc.asset, doc.project, doc.get("department"),
        submit=True, target_location=location,
        transaction_date=doc.get("start_date"),
    )

    if movement_name:
        frappe.db.set_value(
            doc.doctype, doc.name, "custom_asset_movement", movement_name,
            update_modified=False,
        )
        doc.custom_asset_movement = movement_name


CANCEL_ALL_CMD = "frappe.desk.form.linked_with.cancel_all_linked_docs"


def _cancel_all_batch():
    """Documents listed in the current "Cancel All Documents" request, as {(doctype, name)}.

    That request cancels the *linked* documents of the one you pressed Cancel on (the
    document itself is excluded). Returns None when the request is something else.
    """
    if frappe.form_dict.get("cmd") != CANCEL_ALL_CMD:
        return None

    docs = frappe.form_dict.get("docs") or []
    if isinstance(docs, str):
        try:
            docs = json.loads(docs)
        except ValueError:
            return set()
    return {(d.get("doctype"), d.get("name")) for d in docs if isinstance(d, dict)}


def cancel_asset_movements(doc, method=None):
    """Driver History / Equipment Log Register before_cancel: cancel its submitted movements
    and remove its drafts.

    Runs before Frappe's linked-document check, which would otherwise block the cancel
    because the Asset Movement points back to this record.
    """
    movements = frappe.get_all(
        "Asset Movement",
        filters={
            "reference_doctype": doc.doctype,
            "reference_name": doc.name,
            "docstatus": ["in", [0, 1]],
        },
        fields=["name", "docstatus"],
    )

    batch = _cancel_all_batch()
    if batch is not None:
        submitted = [m.name for m in movements if m.docstatus == 1]
        if submitted and not any(("Asset Movement", n) in batch for n in submitted):
            frappe.throw(
                f"{doc.doctype} {doc.name} cannot be cancelled from an Asset Movement. "
                f"Cancel the {doc.doctype} directly."
            )

    frappe.flags.cancelling_movement_source = (doc.doctype, doc.name)
    try:
        for m in movements:
            if m.docstatus == 1:
                movement = frappe.get_doc("Asset Movement", m.name)
                movement.flags.ignore_permissions = True
                movement.flags.from_source_cancel = True
                movement.flags.ignore_links = True
                movement.cancel()
            else:
                frappe.delete_doc("Asset Movement", m.name, ignore_permissions=True)
    finally:
        frappe.flags.cancelling_movement_source = None


SUBMITTABLE_MOVEMENT_SOURCES = ("Driver History", "Equipment Log Register")


def block_movement_cancel_if_source_submitted(doc, method=None):
    """Asset Movement before_cancel: a movement owned by a submitted Driver History or
    Equipment Log Register can only be cancelled by cancelling that document.

    Cancelling a movement never cancels or edits its source document.
    """
    source_doctype = doc.get("reference_doctype")
    source_name = doc.get("reference_name")
    if source_doctype not in SUBMITTABLE_MOVEMENT_SOURCES or not source_name:
        return

    if doc.flags.get("from_source_cancel"):
        return
    if frappe.flags.get("cancelling_movement_source") == (source_doctype, source_name):
        return

    if frappe.db.get_value(source_doctype, source_name, "docstatus") != 1:
        return

    batch = _cancel_all_batch()
    if batch is not None and (source_doctype, source_name) not in batch:
        doc.flags.ignore_links = True
        return

    frappe.throw(
        f"Asset Movement {doc.name} belongs to submitted {source_doctype} "
        f"{source_name}. Cancel the {source_doctype} to cancel this movement."
    )


block_movement_cancel_if_driver_history_submitted = block_movement_cancel_if_source_submitted


def create_equipment_log_movements(doc, method=None):
    """Equipment Log Register on_submit: one submitted transfer per row with an asset and a
    project, linked back on the row in `asset_movement`."""
    for row in doc.equipment_log_item:
        frappe.db.set_value(
            row.doctype, row.name, "asset_movement", None, update_modified=False
        )
        row.asset_movement = None


        location = row.get("location")
        if not row.asset or not (row.project or location):
            continue

        movement_name = _create_asset_transfer(
            doc, row.asset, row.project,
            submit=True, target_location=location,
            transaction_date=row.get("from_date"),
        )


        if movement_name:
            frappe.db.set_value(
                row.doctype, row.name, "asset_movement", movement_name,
                update_modified=False,
            )
            row.asset_movement = movement_name

def _create_asset_transfer(
    doc, asset_name, target_project=None, department=None,
    initial_assignment=False, submit=False, target_location=None,
    transaction_date=None, force=False,
):
    should_submit = submit or doc.doctype == "IT Asset Management"

    asset = frappe.db.get_value(
        "Asset", asset_name, ["custom_project", "company", "location", "department"], as_dict=True
    )
    if not asset:
        return

    project_changed = bool(target_project) and asset.custom_project != target_project
    location_changed = bool(target_location) and asset.location != target_location

    if initial_assignment:
        if asset.custom_project:
            project_changed = False
        if asset.location:
            location_changed = False

    draft = _get_draft_project_transfer(doc, asset_name, asset)

    if not (project_changed or location_changed) and not force:
        if draft:
            frappe.delete_doc("Asset Movement", draft.name, ignore_permissions=True)
        return

    move_date = getdate(transaction_date) if transaction_date else getdate(today())
    latest = _get_latest_movement(asset_name)
    if latest and getdate(latest.transaction_date) > move_date:
        frappe.throw(
            f"Asset {asset_name} already has Asset Movement {latest.name} dated "
            f"{getdate(latest.transaction_date)}, which is after {move_date}. "
            "Cancel it first or use a later date."
        )

    final_project = target_project if project_changed else asset.custom_project
    final_location = target_location if location_changed else asset.location

    if draft:
        row = draft.assets[0]
        row.custom_target_project = final_project
        row.target_location = final_location
        row.department = department or asset.department
        if transaction_date:
            draft.transaction_date = move_date
        draft.save(ignore_permissions=True)
        if should_submit:
            draft.flags.ignore_permissions = True
            draft.submit()
        frappe.msgprint(f"Asset Movement {draft.name} updated for asset {asset_name}.")
        return draft.name

    movement = frappe.new_doc("Asset Movement")
    movement.purpose = "Transfer"
    movement.company = asset.company
    movement.reference_doctype = doc.doctype
    movement.reference_name = doc.name
    movement.transaction_date = move_date
    movement.append("assets", {
        "asset": asset_name,
        "source_location": asset.location,
        "target_location": final_location,
        # the asset's real project before this move (may be empty), so a cancel can restore it
        "custom_source_project": asset.custom_project,
        "custom_target_project": final_project,
        "department": department or asset.department,
    })

    movement.insert(ignore_permissions=True)

    if should_submit:
        movement.flags.ignore_permissions = True
        movement.submit()

    frappe.msgprint(f"Asset Movement {movement.name} created for asset {asset_name}.")
    return movement.name

_create_project_transfer = _create_asset_transfer

def _get_draft_project_transfer(doc, asset_name, asset):
    drafts = frappe.get_all(
        "Asset Movement",
        filters={
            "reference_doctype": doc.doctype,
            "reference_name": doc.name,
            "purpose": "Transfer",
            "docstatus": 0,
        },
        pluck="name",
        order_by="creation desc",
    )
    for name in drafts:
        movement = frappe.get_doc("Asset Movement", name)
        if len(movement.assets) != 1:
            continue

        row = movement.assets[0]
        if (
            row.asset == asset_name
            and (not asset.custom_project or row.custom_source_project == asset.custom_project)
            and row.source_location == asset.location
        ):
            return movement
