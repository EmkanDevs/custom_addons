// Small helpers and the Score History box of the Evaluations tab.
// Many people show one row each with a small line. One person shows a chart and the questions behind the score.

class KpiUi {
	static esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	// Initials in a colour that belongs to the name.
	static avatar(name) {
		const words = String(name).replace(/\s+/g, " ").trim().split(" ");
		const initials = ((words[0] || "")[0] || "") + ((words.length > 1 ? words[words.length - 1][0] : "") || "");
		let hash = 0;
		for (const ch of String(name)) hash = (hash * 31 + ch.charCodeAt(0)) % 360;
		return `<span class="kpi-avatar" style="background:hsl(${hash}, 52%, 44%)">${KpiUi.esc(initials.toUpperCase())}</span>`;
	}

	static person(name) {
		return `<span class="kpi-person">${KpiUi.avatar(name)}${KpiUi.esc(name)}</span>`;
	}

	// A bar and a value out of 5. Green from 4, amber from 3, red below.
	static score(value) {
		if (value == null) return `<span class="text-muted">-</span>`;
		const band = value >= 4 ? "good" : value >= 3 ? "mid" : "low";
		return `<span class="kpi-score kpi-score-${band}"><span class="kpi-score-bar"><span style="width:${Math.round((value / 5) * 100)}%"></span></span>
			<b>${value.toFixed(2)}/5</b></span>`;
	}

	// head is [[label, isNumber, hint?], ...], body is a list of row strings.
	static table(head, body) {
		if (!body.length) return KpiUi.empty();
		const th = head.map(([label, num, hint]) => `<th class="${num ? "num" : ""}">${KpiUi.esc(__(label))}${KpiUi.hint(hint)}</th>`).join("");
		return `<table class="kpi-table"><thead><tr>${th}</tr></thead><tbody>${body.join("")}</tbody></table>`;
	}

	static hint(text) {
		return text ? ` <span class="kpi-hint" tabindex="0" title="${KpiUi.esc(__(text))}">?</span>` : "";
	}

	static empty(title = "No data for these filters", hint = "Try a wider period, or clear the filters.") {
		return `<div class="kpi-empty"><div class="kpi-empty-title">${KpiUi.esc(__(title))}</div>
			<div class="text-muted">${KpiUi.esc(__(hint))}</div></div>`;
	}

	// Arrow against an earlier value. Nothing to compare with shows a dash.
	static change(now, before) {
		if (before == null) return `<span class="text-muted">-</span>`;
		const diff = Math.round((now - before) * 100) / 100;
		if (!diff) return `<span class="kpi-change kpi-flat">=</span>`;
		return `<span class="kpi-change kpi-${diff > 0 ? "up" : "down"}">${diff > 0 ? "▲ +" : "▼ "}${diff.toFixed(2)}</span>`;
	}
}

class KpiScoreHistory {
	constructor({ el }) {
		this.$el = $(el);
		this.chart = null;
	}

	// `total` counts all people, not only this page: a last page with one person is still the team table.
	render(people, total = people.length) {
		this.destroy_chart();
		if (!people.length) {
			return this.$el.html(KpiUi.empty("No submitted evaluations yet", "Scores appear here once an evaluation is submitted."));
		}
		if (people.length > 1 || total > 1) return this.$el.html(this.team_table(people));
		this.person(people[0]);
	}

	destroy_chart() {
		if (!this.chart) return;
		try { this.chart.destroy(); } catch (e) {}
		this.chart = null;
	}

	// ---- many people: one row each

	team_table(people) {
		const rows = people.map((p) => {
			const last = p.points[p.points.length - 1];
			const before = p.points.length > 1 ? p.points[p.points.length - 2].score : null;
			const tip = p.points.map((pt) => `${this.period(pt)}: ${pt.score.toFixed(2)}/5`).join("\n");
			return `<tr><td class="kpi-strong">${KpiUi.person(p.full_name)}</td>
				<td title="${KpiUi.esc(tip)}">${this.sparkline(p.points)}</td><td class="num">${p.points.length}</td>
				<td>${KpiUi.score(last.score)}</td><td class="num">${KpiUi.change(last.score, before)}</td></tr>`;
		});
		const head = [["Storekeeper"], ["Scores over time"], ["Evaluations", true], ["Latest"], ["Change", true]];
		return KpiUi.table(head, rows);
	}

	// Scores run 0 to 5 up the height. One evaluation shows as a single dot.
	sparkline(points) {
		const w = 140, h = 30, pad = 4;
		const x = (i) => (points.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (points.length - 1));
		const y = (score) => h - pad - (score / 5) * (h - 2 * pad);
		const path = points.map((pt, i) => `${x(i).toFixed(1)},${y(pt.score).toFixed(1)}`).join(" ");
		const dots = points.map((pt, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(pt.score).toFixed(1)}" r="2.5"></circle>`).join("");
		return `<svg class="kpi-spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline points="${path}" fill="none"></polyline>${dots}</svg>`;
	}

	// ---- one person: chart, then the questions

	person(p) {
		const last = p.points[p.points.length - 1];
		const before = p.points.length > 1 ? p.points[p.points.length - 2].score : null;
		const summary = `<div class="kpi-hist-sum">${KpiUi.person(p.full_name)}
			<span>${KpiUi.score(last.score)}</span><span>${KpiUi.change(last.score, before)}</span>
			<span class="text-muted">${__("{0} evaluations", [p.points.length])}</span></div>`;
		const chart = p.points.length > 1
			? `<div class="kpi-hist-chart"></div>`
			: `<div class="text-muted kpi-hist-note">${__("A chart appears after the second evaluation.")}</div>`;
		this.$el.html(`${summary}${chart}${this.question_table(p.questions)}`);
		if (p.points.length > 1) this.draw(this.$el.find(".kpi-hist-chart")[0], p.points);
	}

	draw(host, points) {
		this.chart = new frappe.Chart(host, {
			type: "line",
			height: 220,
			colors: ["#2563eb"],
			axisOptions: { xIsSeries: true, xAxisMode: "tick", yAxisMode: "span" },
			lineOptions: { dotSize: 5, regionFill: 1 },
			valuesOverPoints: 1,
			data: {
				labels: points.map((pt) => moment(pt.to_date).format("DD MMM YY")),
				datasets: [{ name: __("Score"), values: points.map((pt) => pt.score) }],
			},
		});
	}

	// What drove the score: each question's average over all evaluations, the latest rating and its change.
	question_table(questions) {
		if (!questions.length) return "";
		const rows = questions.map((q) => `<tr><td>${KpiUi.esc(q.question)}</td><td class="num"><b>${q.average.toFixed(2)}</b></td>
			<td class="num">${q.latest}</td><td class="num">${KpiUi.change(q.latest, q.previous)}</td></tr>`);
		const head = [["Question"], ["Average", true, "Average of all submitted evaluations, out of 5."], ["Latest", true], ["Change", true, "Latest rating against the one before."]];
		return `<div class="kpi-scroll kpi-hist-questions">${KpiUi.table(head, rows)}</div>`;
	}

	period(point) {
		const f = (d) => moment(d).format("DD MMM YYYY");
		return `${f(point.from_date)} ${__("to")} ${f(point.to_date)}`;
	}
}
