import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# Fields used by advance recovery and retention on Sales Order / Sales Invoice
# (doc_events/sales_invoice.py, payment_entry.py, Advance Payment and Retention reports).
# Same definitions as the ALS fixtures (the shortfall reason exists only on the CPC site).


def execute():
	create_custom_fields(
		{
			"Sales Order": [
				{"fieldname": "retention", "label": "Retention", "fieldtype": "Percent", "insert_after": "tax_id"},
				{"fieldname": "advance_payment", "label": "Advance Payment", "fieldtype": "Percent", "insert_after": "retention"},
			],
			"Sales Invoice": [
				{"fieldname": "retention_amount", "label": "Retention Amount", "fieldtype": "Currency", "insert_after": "total_net_weight"},
				{"fieldname": "retention", "label": "Retention", "fieldtype": "Percent", "insert_after": "retention_amount"},
				{"fieldname": "advance_payment", "label": "Advance Payment", "fieldtype": "Percent", "insert_after": "retention"},
				{"fieldname": "custom_cpc_recovery_shortfall_reason", "label": "Recovery Shortfall Reason", "fieldtype": "Small Text", "insert_after": "advance_payment"},
				{"fieldname": "custom_outstanding_amount_in_words", "label": "Outstanding Amount in Words", "fieldtype": "Data", "insert_after": "outstanding_amount"},
				{"fieldname": "custom_outstanding_value_", "label": "Outstanding Amount", "fieldtype": "Currency", "insert_after": "custom_outstanding_amount_in_words"},
			],
		},
		ignore_validate=True,
	)
