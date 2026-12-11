// Score History box of the Evaluations tab. Many people show one row each with a small line.
// One person (a staff user, or one picked accountant) shows a chart and the questions behind the score.

class AcScoreHistory {
	constructor({ el }) {
		this.$el = $(el);
		this.chart = null;
	}

	render(people) {
		this.destroy_chart();
		if (!people.length) {
			return this.$el.html(AcUi.empty("No submitted evaluations yet", "Scores appear here once an evaluation is submitted.", ""));
		}
		if (people.length > 1) return this.$el.html(this.team_table(people));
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
			return `<tr><td class="kpi-strong"><span class="it-person">${AcUi.avatar(p.full_name)}${AcUi.esc(p.full_name)}</span></td>
				<td title="${AcUi.esc(tip)}">${this.sparkline(p.points)}</td><td class="num">${p.points.length}</td>
				<td>${AcUi.score(last.score)}</td><td class="num">${this.change(last.score, before)}</td></tr>`;
		});
		const head = [["Accountant"], ["Scores over time"], ["Evaluations", true], ["Latest"], ["Change", true]];
		return AcUi.table(head, rows);
	}

	// Scores run 0 to 5 up the height. One evaluation shows as a single dot.
	sparkline(points) {
		const w = 140, h = 30, pad = 4;
		const x = (i) => (points.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (points.length - 1));
		const y = (score) => h - pad - (score / 5) * (h - 2 * pad);
		const path = points.map((pt, i) => `${x(i).toFixed(1)},${y(pt.score).toFixed(1)}`).join(" ");
		const dots = points.map((pt, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(pt.score).toFixed(1)}" r="2.5"></circle>`).join("");
		return `<svg class="ac-spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline points="${path}" fill="none"></polyline>${dots}</svg>`;
	}

	// ---- one person: chart, then the questions

	person(p) {
		const last = p.points[p.points.length - 1];
		const before = p.points.length > 1 ? p.points[p.points.length - 2].score : null;
		const summary = `<div class="ac-hist-sum"><span class="it-person">${AcUi.avatar(p.full_name)}${AcUi.esc(p.full_name)}</span>
			<span>${AcUi.score(last.score)}</span><span>${this.change(last.score, before)}</span>
			<span class="text-muted">${__("{0} evaluations", [p.points.length])}</span></div>`;
		const chart = p.points.length > 1 ? `<div class="ac-hist-chart"></div>` : `<div class="text-muted ac-hist-note">${__("A chart appears after the second evaluation.")}</div>`;
		this.$el.html(`${summary}${chart}${this.question_table(p.questions)}`);
		if (p.points.length > 1) this.draw(this.$el.find(".ac-hist-chart")[0], p.points);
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
		const rows = questions.map((q) => `<tr><td>${AcUi.esc(q.question)}</td><td class="num"><b>${q.average.toFixed(2)}</b></td>
			<td class="num">${q.latest}</td><td class="num">${this.change(q.latest, q.previous)}</td></tr>`);
		const head = [["Question"], ["Average", true, "Average of all submitted evaluations, out of 5."], ["Latest", true], ["Change", true, "Latest rating against the one before."]];
		return `<div class="kpi-scroll ac-hist-questions">${AcUi.table(head, rows)}</div>`;
	}

	// ---- shared

	change(now, before) {
		if (before == null) return `<span class="text-muted">-</span>`;
		const diff = Math.round((now - before) * 100) / 100;
		if (!diff) return `<span class="ac-change ac-flat">=</span>`;
		return `<span class="ac-change ac-${diff > 0 ? "up" : "down"}">${diff > 0 ? "▲ +" : "▼ "}${diff.toFixed(2)}</span>`;
	}

	period(point) {
		const f = (d) => moment(d).format("DD MMM YYYY");
		return `${f(point.from_date)} ${__("to")} ${f(point.to_date)}`;
	}
}
