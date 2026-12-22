app_name = "custom_addons"
app_title = "Custom Addons"
app_publisher = "Administrator"
app_description = "Custom Apps"
app_email = "admin@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "custom_addons",
# 		"logo": "/assets/custom_addons/logo.png",
# 		"title": "Custom Addons",
# 		"route": "/custom_addons",
# 		"has_permission": "custom_addons.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/custom_addons/css/custom_addons.css"
# app_include_js = "/assets/custom_addons/js/custom_addons.js"

# include js, css files in header of web template
# web_include_css = "/assets/custom_addons/css/custom_addons.css"
# web_include_js = "/assets/custom_addons/js/custom_addons.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "custom_addons/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "custom_addons/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "custom_addons.utils.jinja_methods",
# 	"filters": "custom_addons.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "custom_addons.install.before_install"
# after_install = "custom_addons.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "custom_addons.uninstall.before_uninstall"
# after_uninstall = "custom_addons.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "custom_addons.utils.before_app_install"
# after_app_install = "custom_addons.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "custom_addons.utils.before_app_uninstall"
# after_app_uninstall = "custom_addons.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "custom_addons.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"custom_addons.tasks.all"
# 	],
# 	"daily": [
# 		"custom_addons.tasks.daily"
# 	],
# 	"hourly": [
# 		"custom_addons.tasks.hourly"
# 	],
# 	"weekly": [
# 		"custom_addons.tasks.weekly"
# 	],
# 	"monthly": [
# 		"custom_addons.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "custom_addons.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "custom_addons.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "custom_addons.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["custom_addons.utils.before_request"]
# after_request = ["custom_addons.utils.after_request"]

# Job Events
# ----------
# before_job = ["custom_addons.utils.before_job"]
# after_job = ["custom_addons.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"custom_addons.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

override_whitelisted_methods = {
    "erpnext.buying.doctype.request_for_quotation.request_for_quotation.make_supplier_quotation_from_rfq":"custom_addons.custom_addons.override.request_for_quotation.make_supplier_quotation_from_rfq",
    "erpnext.accounts.doctype.journal_entry.journal_entry.get_account_details_and_party_type": "custom_addons.custom_addons.override.journal_entry.get_account_details_and_party_type",
    "erpnext.assets.doctype.asset.asset.make_asset_movement": "custom_addons.custom_addons.override.asset.make_asset_movement",
    # Stock Entry from a Material Request fetches the Project.
    "erpnext.stock.doctype.material_request.material_request.make_stock_entry": "custom_addons.custom_addons.override.material_request.make_stock_entry",
    # Asset Repair: a linked Purchase Invoice adds its Net Total to the Repair Cost.
    "erpnext.assets.doctype.asset_repair.asset_repair.get_repair_cost_for_purchase_invoice": "custom_addons.custom_addons.asset_repair.repair.get_repair_cost_for_purchase_invoice",
}

override_doctype_class = {
	"Expense Claim": "custom_addons.custom_addons.override.expense_claim.ExpenseClaim",
	"Asset Movement": "custom_addons.custom_addons.override.asset_movement.AssetMovement",
}

doc_events = {
    "Supplier": {
        "before_rename": "custom_addons.custom_addons.doc_events.party_merge.before_rename",
        "after_rename": "custom_addons.custom_addons.doc_events.party_merge.after_rename",
    },
    "Customer": {
        "before_rename": "custom_addons.custom_addons.doc_events.party_merge.before_rename",
        "after_rename": "custom_addons.custom_addons.doc_events.party_merge.after_rename",
    },
    "Material Request": {
        "validate": "custom_addons.custom_addons.doc_events.material_request_dimensions.validate_item_dimensions",
    },
    "Purchase Receipt":{
        "validate":[
            "custom_addons.custom_addons.doc_events.purchase_receipt.validate",
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate"
        ],
        "on_cancel":"custom_addons.custom_addons.doc_events.purchase_receipt.on_cancel",
        "after_insert":"custom_addons.custom_addons.doc_events.purchase_receipt.after_insert",
    },
    "Expense Claim":{
        "validate":"custom_addons.custom_addons.doc_events.expense_claim.validate",
        "on_cancel":"custom_addons.custom_addons.doc_events.expense_claim.on_cancel",
    },
    "Supplier Quotation":{
        "on_cancel":"custom_addons.custom_addons.doc_events.supplier_quotation.on_cancel",
    },
    "Request for Quotation":{
        "on_submit":"custom_addons.custom_addons.doc_events.request_for_quotation.on_submit",
    },
    # "Purchase Order":{
    #     "after_insert":"custom_addons.custom_addons.doc_events.purchase_order.after_insert",
    # },
    "Salary Component": {
        "validate": "custom_addons.custom_addons.doc_events.salary_component.validate"
    },
    "Purchase Invoice": {
        "before_validate": "custom_addons.custom_addons.doc_events.purchase_invoice.before_validate",
        "validate": [
            "custom_addons.custom_addons.doc_events.purchase_invoice.validate",
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate"
        ],
        "on_submit": "custom_addons.custom_addons.doc_events.purchase_invoice.on_submit",
        "on_cancel": "custom_addons.custom_addons.doc_events.purchase_invoice.on_cancel",
    },
    # "Blanket Order": {
    #     "on_submit": "custom_addons.custom_addons.doc_events.blanket_order.on_submit",
    # }, 
    "Item": {
        "validate": "custom_addons.custom_addons.doc_events.item.validate_stock_blanket_exclusivity"
    },
    # Asset tracking, same as cpc: IT Asset Management, Driver History and Equipment Log
    # Register create Asset Movements, which keep the asset's project and location current.
    "Asset Movement" :{
        "validate": "custom_addons.custom_addons.doc_events.asset_movement.set_target_project",
        "on_submit": "custom_addons.custom_addons.doc_events.asset_movement.update_asset_project",
        "before_cancel": "custom_addons.custom_addons.doc_events.asset_movement.block_movement_cancel_if_source_submitted",
        "on_cancel": [
            "custom_addons.custom_addons.doc_events.asset_movement.update_asset_project",
            "custom_addons.custom_addons.doc_events.asset_movement.clear_assignment_link_on_cancel",
        ],
    },
    "IT Asset Management": {
        "validate": [
            "custom_addons.custom_addons.doc_events.asset_movement.validate_locked_assignment_rows",
            "custom_addons.custom_addons.doc_events.asset_movement.validate_single_new_assignment_row",
        ],
        "on_update": "custom_addons.custom_addons.doc_events.asset_movement.create_asset_movement",
    },
    "Driver History": {
        "on_submit": "custom_addons.custom_addons.doc_events.asset_movement.create_asset_movement_on_submit",
        "before_cancel": "custom_addons.custom_addons.doc_events.asset_movement.cancel_asset_movements",
    },
    "Equipment Log Register": {
        "on_submit": "custom_addons.custom_addons.doc_events.asset_movement.create_equipment_log_movements",
        "before_cancel": "custom_addons.custom_addons.doc_events.asset_movement.cancel_asset_movements",
    },
    "Payment Entry" :{
        "on_update": "custom_addons.custom_addons.doc_events.payment_entry.on_update",
        "on_submit": "custom_addons.custom_addons.doc_events.payment_entry.on_submit",
        "on_cancel": "custom_addons.custom_addons.doc_events.payment_entry.on_cancel",
        "validate": [
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate"         
        ]
    },
    "Sales Invoice" :{
        "before_validate": "custom_addons.custom_addons.doc_events.sales_invoice.validate",
        "validate": [
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate"
        ]
    },
    "Delivery Note" :{
        "validate": [
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate"
        ]
    },
    "Journal Entry" :{
        "before_validate": "custom_addons.custom_addons.doc_events.journal_entry.before_validate",
        "validate": [
            "custom_addons.custom_addons.doc_events.journal_entry.validate",
            "custom_addons.custom_addons.doc_events.project_dimension_validation.validate",
            "custom_addons.custom_addons.doc_events.accounting_dimension_validation.validate",
        ]
    },
    "Stock Entry": {
        "validate": "custom_addons.custom_addons.doc_events.stock_entry.validate",
        # Automatic Asset Repair from a Material Issue row that has an Asset.
        "on_submit": "custom_addons.custom_addons.asset_repair.material_issue.on_submit",
        "before_cancel": "custom_addons.custom_addons.asset_repair.material_issue.before_cancel",
        "on_cancel": "custom_addons.custom_addons.asset_repair.material_issue.on_cancel",
    },
    "Asset Repair": {
        "validate": "custom_addons.custom_addons.asset_repair.repair.validate",
        "after_insert": "custom_addons.custom_addons.asset_repair.repair.after_insert",
        "on_trash": "custom_addons.custom_addons.asset_repair.repair.on_trash",
        "on_update": "custom_addons.custom_addons.asset_repair.repair.keep_asset_out_of_order",
        "on_submit": "custom_addons.custom_addons.asset_repair.repair.keep_asset_out_of_order",
        "on_cancel": "custom_addons.custom_addons.asset_repair.repair.keep_asset_out_of_order",
        "after_delete": "custom_addons.custom_addons.asset_repair.repair.keep_asset_out_of_order",
    },
    
    
}

scheduler_events = {
    "hourly": [
        "custom_addons.custom_addons.doctype.helpdesk_request.helpdesk_request.check_and_close_timeout_tickets"
    ],

     "daily": [
        "custom_addons.custom_addons.doctype.gov_document_expiration.gov_document_expiration.renewal_status",
        "custom_addons.custom_addons.doctype.gov_document_expiration.gov_document_expiration.send_expiration_reminders",
        "custom_addons.custom_addons.doctype.rental_contract.rental_contract.send_rental_reminders_electric_and_water",
        "custom_addons.custom_addons.doctype.rental_contract.rental_contract.send_rent_payment_reminders",
        
    ],
    "daily_maintenance": [
        "custom_addons.custom_addons.override.asset.post_depreciation_entries"
    ],
}

doctype_js = {
            "Request for Quotation":"public/js/request_for_quotation.js",
            "Expense Claim":"public/js/expense_claim.js",
            "Supplier Quotation":"public/js/supplier_quotation.js",
            "Employee" : "public/js/employee.js",
            "Timesheet" : "public/js/timesheet.js",
            "Rental Equipment Timesheet": "public/js/rental_equipment_timesheet_list.js",
            "Medical Insurance Sheet":    "public/js/medical_insurance_sheet_list.js",
            "Salary Slip":                "public/js/salary_slip_list.js",
            "Material Request":"public/js/material_request.js",
            "Purchase Invoice": "public/js/purchase_invoice.js",
            "Blanket Order": "public/js/blanket_order.js",
            "Journal Entry":"public/js/journal_entry.js",
            "Item":"public/js/item.js",
            "Asset Movement":"public/js/asset_movement.js",
            "Sales Invoice":"public/js/sales_invoice.js",
            "Sales Order":"public/js/sales_order.js",
            "Asset Repair":"public/js/asset_repair.js",

}

app_include_js = [
    "https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js",
    "/assets/custom_addons/js/report_print_fix.js"
]

doctype_list_js = {
    "Timesheet": "public/js/timesheet_list.js",
    "Rental Equipment Timesheet": "public/js/rental_equipment_timesheet_list.js",
    "Medical Insurance Sheet":    "public/js/medical_insurance_sheet_list.js",
    "Salary Slip":                "public/js/salary_slip_list.js",
    "Employee": "public/js/employee_list.js",
    
    

}

fixtures = [
    {
        "dt": "Custom Field",
        "or_filters": [
            ["fieldname", "=", "custom_entry_type"],
            ["name", "=", "Department-cost_center"],
            ["name", "in", ["Account-custom_party_required_employee", "Account-custom_required_party_type","Stock Entry-custom_material_request_references"]],
            # Petty cash receipt fields, same as cpc. The Warehouse KPI page reads custom_petty_cash.
            ["name", "in", ["Stock Entry-custom_petty_cash", "Stock Entry-custom_employee", "Stock Entry-custom_employee_name", "Stock Entry-custom_delivery_note"]],
            # Asset tracking links, same as cpc.
            ["name", "in", ["Driver History-custom_asset_movement", "IT Asset Assigned User2-custom_asset_movement"]],
        ]
    },
    {
        "dt": "Report",
        "filters": [
            ["name", "=", "List of Project Permits Report"]
        ]
    },
    {
        "dt": "Workflow State",
        "filters": [
            ["name", "in", ["Draft", "To Approve", "Approved", "Rejected", "Pending Technical/Quality", "Pending Procurement", "Pending Finance", "Withdrawn", "Send for Approval", "Pending Approval (Project Manager)", "Pending Approval (Accounting)", "Pending Approval(Department Head)", "Submitted"]]
        ]
    },
    {
        "dt": "Workflow Action Master",
        "filters": [
            ["name", "in", ["Review", "Approve", "Reject", "Submit for Approval", "Withdraw", "Submit", "Reroute"]]
        ]
    },
    {
        "dt": "Workflow",
        "filters": [
            ["name", "in", ["New Item Request Approval", "PO Amendment Log Approval", "Purchase Receipt V0.2"]]
        ]
    },
]

from custom_addons.custom_addons.override.asset import _make_journal_entry_for_depreciation
import erpnext.assets.doctype.asset.depreciation as depreciation_module

depreciation_module._make_journal_entry_for_depreciation = (
    _make_journal_entry_for_depreciation
)

from custom_addons.custom_addons.override.journal_entry import apply_monkey_patches
apply_monkey_patches()
