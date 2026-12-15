// Calls made in the same moment travel to the server as one request. Each request has a fixed cost (about a third
// of a second on a busy server), far more than the queries themselves, so one request is faster than four.

const PU_BATCHABLE = ["get_dashboard", "get_staff", "get_team_average", "get_documents", "get_document_rows", "get_attention",
	"get_attention_rows", "get_pipeline", "get_pipeline_rows", "get_spend", "get_todo"];
const PU_WARM_SECONDS = 20; // an early answer that nobody asked for is dropped after this

class PuBatch {
	constructor() {
		this.queue = [];
		this.timer = null;
		this.warm = new Map(); // key -> promise, answers fetched before the page asked
	}

	key(method, args) {
		return method + JSON.stringify(args || {});
	}

	call(method, args = {}) {
		if (!PU_BATCHABLE.includes(method)) return frappe.xcall(PU_API + method, args);
		const key = this.key(method, args);
		if (this.warm.has(key)) {
			const early = this.warm.get(key);
			this.warm.delete(key);
			return early;
		}
		return new Promise((resolve, reject) => {
			this.queue.push({ method, args, resolve, reject });
			if (!this.timer) this.timer = setTimeout(() => this.flush(), 0);
		});
	}

	// Fetch answers now, for calls the page is sure to make. If the page asks differently, they are simply unused.
	prefetch(calls) {
		const promises = this.send(calls);
		calls.forEach(([method, args], i) => {
			const key = this.key(method, args);
			const answer = promises.then((results) => this.settle(results[i]));
			answer.catch(() => {}); // an unused failure is not an error
			this.warm.set(key, answer);
			setTimeout(() => this.warm.get(key) === answer && this.warm.delete(key), PU_WARM_SECONDS * 1000);
		});
	}

	flush() {
		const items = this.queue;
		this.queue = [];
		this.timer = null;
		if (items.length === 1) {
			const [{ method, args, resolve, reject }] = items;
			return frappe.xcall(PU_API + method, args).then(resolve, reject);
		}
		this.send(items.map(({ method, args }) => [method, args])).then(
			(results) => items.forEach((item, i) => {
				try {
					item.resolve(this.settle(results[i]));
				} catch (e) {
					frappe.msgprint({ message: e.message, indicator: "red" });
					item.reject(e);
				}
			}),
			(error) => items.forEach((item) => item.reject(error))
		);
	}

	send(calls) {
		return frappe.xcall(PU_API + "get_batch", { calls: JSON.stringify(calls) });
	}

	settle(result) {
		if (result.error) throw new Error(result.error);
		return result.data;
	}
}
