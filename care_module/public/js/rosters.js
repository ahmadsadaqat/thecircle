frappe.provide("care_module");
care_module.roster = function (wrapper, view) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __(view), single_column: true });
	const root = $("<section class='care-board'>").appendTo(page.main);
	const makeup = view === "Makeup Roster",
		calendar = view === "Master Weekly Calendar";
	const child = view === "Child Roster",
		room = view === "Room Roster",
		staff = view === "Therapist Roster";
	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	const m = (t) => Number(t.split(":")[0]) * 60 + Number(t.split(":")[1]);
	const time = (n) => [Math.floor(n / 60), n % 60].map((v) => String(v).padStart(2, "0")).join(":");
	const date = (d) => moment(d).format("ddd D MMM");
	const now = () => frappe.datetime.get_today();
	const week = () => moment(now()).startOf("isoWeek").format("YYYY-MM-DD");
	const fields = {},
		presets = frappe.route_options || {};
	frappe.route_options = null;
	let span = 7,
		seq = 0,
		ready = false;
	const add = (key, label, type, options, def) =>
		(fields[key] = page.add_field({
			fieldname: key,
			label: __(label),
			fieldtype: type,
			options,
			default: presets[key] || def,
			change: () => {
				if (ready) refresh();
			},
		}));
	if (!makeup) add("from_date", "Starting", "Date", null, week());
	add("branch", "Branch", "Link", "Branch");
	add("therapy_type", "Therapy", "Link", "Therapy Type");
	if (child || makeup) add("child", "Child", "Link", "Child Profile");
	if (staff || makeup) add("therapist", "Therapist", "Link", "Employee");
	if (room) add("therapy_room", "Room", "Link", "Therapy Room");
	add(
		"status",
		"Status",
		"Select",
		makeup
			? "\nPending\nApproved\nScheduled\nCompleted\nRejected\nExpired"
			: "\nScheduled\nCompleted\nChild Absent\nCancelled\nRescheduled",
	);
	const colors = {
		Scheduled: "blue",
		Completed: "green",
		"Child Absent": "red",
		Makeup: "orange",
		Substitute: "purple",
		"Leave / Cancelled": "grey",
	};
	const legend =
		'<div class="care-key">' +
		Object.entries(colors)
			.map(([label, color]) => '<span class="care-' + color + '">' + esc(__(label)) + "</span>")
			.join("") +
		"</div>";
	const link = (dt, id, label) =>
		'<button class="care-link" data-dt="' +
		esc(dt) +
		'" data-id="' +
		esc(id) +
		'">' +
		esc(label) +
		"</button>";
	const btn = (a, l) =>
		'<button class="btn btn-default btn-sm" data-action="' + a + '">' + esc(__(l)) + "</button>";
	function event(r, d) {
		const canceled = ["Cancelled", "Rescheduled"].includes(r.status);
		const color = canceled
			? "grey"
			: r.status === "Child Absent"
				? "red"
				: r.session_type === "Makeup"
					? "orange"
					: r.is_substitute
						? "purple"
						: colors[r.status];
		const tags = [
			r.status,
			r.session_type === "Makeup" ? "Makeup" : "",
			r.is_substitute ? "Substitute" : "",
		].filter(Boolean);
		return (
			'<button class="care-event care-' +
			color +
			'" data-dt="Therapy Schedule" data-id="' +
			esc(r.name) +
			'"><b>' +
			esc(r.start_time.slice(0, 5) + "–" + r.end_time.slice(0, 5)) +
			"</b><br>" +
			esc(r.children.map((id) => d.children[id] || id).join(", ")) +
			"<small>" +
			esc(d.therapy_names[r.therapy_type] || r.therapy_type) +
			" · " +
			esc(d.therapists[r.therapist] || r.therapist) +
			"<br>" +
			esc(d.rooms[r.therapy_room] || r.therapy_room) +
			"</small><b>" +
			esc(tags.join(" · ")) +
			"</b></button>"
		);
	}
	function slots(d, id, day) {
		const info = room ? { windows: [[540, 1020]] } : d.availability[id]?.[day];
		if (!info || info.block)
			return '<span class="care-block">' + esc(info?.block || "Off duty") + "</span>";
		const taken = d.busy.filter((x) => x[0] === id && x[1] === day);
		const full = info.limit && taken.length >= info.limit;
		let out = info.pause
			? '<span class="care-block">Break ' + time(info.pause[0]) + "–" + time(info.pause[1]) + "</span>"
			: "";
		if (full) return out + '<span class="care-block">Daily limit</span>';
		for (const [a, b] of info.windows) {
			for (let i = a; i + d.duration <= b; i += 30) {
				if (
					(info.pause && i < info.pause[1] && i + d.duration > info.pause[0]) ||
					taken.some((x) => i < x[3] && i + d.duration > x[2])
				)
					continue;
				const attrs = d.manage
					? 'data-slot="' + time(i) + '" data-key="' + esc(id) + '" data-date="' + esc(day) + '"'
					: "disabled";
				out += '<button class="care-free" ' + attrs + ">" + time(i) + " · Available</button>";
			}
		}
		return out;
	}
	function grid(d) {
		const head = (labels) =>
			"<thead><tr>" +
			labels
				.map(
					(v) =>
						'<th class="' +
						(v === now() ? "care-today" : "") +
						'">' +
						esc(d.dates?.includes(v) ? date(v) : v) +
						"</th>",
				)
				.join("") +
			"</tr></thead>";
		const tr = (title, cells) =>
			"<tr><th>" + title + "</th>" + cells.map((x) => "<td>" + x + "</td>").join("") + "</tr>";
		if (makeup) {
			return (
				head(["Child / Therapist", "Approval & status", "Missed", "Replacement", "Action"]) +
				"<tbody>" +
				d.makeups
					.map((r) =>
						tr(link("Child Profile", r.child, r.child) + "<br>" + esc(r.original_therapist), [
							'<span class="care-event care-' +
								(r.status === "Completed"
									? "green"
									: r.status === "Rejected" || r.status === "Expired"
										? "grey"
										: "orange") +
								'">' +
								esc(r.status) +
								"</span>",
							link("Therapy Schedule", r.original_schedule, r.missed_date),
							r.replacement_schedule
								? link(
										"Therapy Schedule",
										r.replacement_schedule,
										r.replacement_date + " " + r.replacement_time,
									) +
									"<br>" +
									esc(r.replacement_therapist)
								: "—",
							link(
								"Makeup Session",
								r.name,
								r.status === "Approved" ? "Schedule makeup" : r.name,
							),
						]),
					)
					.join("") +
				"</tbody>"
			);
		}
		let rows = [];
		if (calendar) {
			const hours = [
				...new Set([
					...Array.from({ length: 9 }, (_, i) => (i + 9) * 60),
					...d.events.map((r) => m(r.start_time)),
				]),
			].sort((a, b) => a - b);
			rows = hours.map((hour) =>
				tr(
					time(hour),
					d.dates.map((day) =>
						d.events
							.filter((r) => r.session_date === day && m(r.start_time) === hour)
							.map((r) => event(r, d))
							.join(""),
					),
				),
			);
		} else {
			const list = child ? d.children : room ? d.rooms : d.therapists;
			rows = Object.entries(list)
				.filter(([id]) => !child || !fields.child.get_value() || fields.child.get_value() === id)
				.map(([id, label]) =>
					tr(
						child ? link("Child Profile", id, label) : esc(label),
						d.dates.map((day) => {
							const items = d.events.filter(
								(r) =>
									r.session_date === day &&
									(child
										? r.children.includes(id)
										: id === (room ? r.therapy_room : r.therapist)),
							);
							return items.map((r) => event(r, d)).join("") + (child ? "" : slots(d, id, day));
						}),
					),
				);
		}
		return (
			head([calendar ? "Time" : view.split(" ")[0], ...d.dates]) +
			"<tbody>" +
			rows.join("") +
			"</tbody>"
		);
	}
	async function refresh() {
		const request = ++seq,
			filters = {};
		for (const [k, f] of Object.entries(fields)) if (f.get_value()) filters[k] = f.get_value();
		if (!makeup) {
			filters.from_date = filters.from_date || week();
			filters.to_date = frappe.datetime.add_days(filters.from_date, span - 1);
		}
		const d = await frappe.xcall("care_module.api.roster", { view, filters });
		if (seq !== request) return;
		const nav = makeup
			? "<strong>Makeup requests · " + d.makeups.length + "</strong>"
			: "<strong>" +
				esc(date(filters.from_date) + (span > 1 ? " – " + date(filters.to_date) : "")) +
				"</strong>" +
				btn("prev", "Previous") +
				btn("today", "Today") +
				btn("next", "Next") +
				btn("mode", span === 7 ? "Day" : "Week");
		root.html(
			'<div class="care-toolbar">' +
				nav +
				btn("refresh", "Refresh") +
				(child ? btn("print", "Print / Save PDF") : "") +
				"</div>" +
				legend +
				'<div class="care-grid"><table>' +
				grid(d) +
				"</table></div>",
		);
		if (!root.find("tbody tr").length)
			root.append($("<p class='text-muted p-3'>").text(__("No matching records.")));
		root.off("click").on("click", "button", function () {
			const t = this.dataset;
			if (t.dt) {
				if (
					t.dt === "Makeup Session" &&
					d.makeups.find((r) => r.name === t.id)?.status === "Approved"
				) {
					care_module.schedule_now = t.id;
				}
				return frappe.set_route("Form", t.dt, t.id);
			}
			if (t.slot)
				return frappe.new_doc("Therapy Schedule", {
					branch: d.branches[t.key],
					therapy_type: filters.therapy_type,
					[room ? "therapy_room" : "therapist"]: t.key,
					start_time: t.slot + ":00",
					session_date: t.date,
				});
			if (t.action === "print") {
				const copy = root.clone().addClass("care-copy").appendTo("body");
				document.body.classList.add("care-print");
				try {
					window.print();
				} finally {
					copy.remove();
					document.body.classList.remove("care-print");
				}
			} else if (t.action === "mode") {
				span = span === 7 ? 1 : 7;
				refresh();
			} else if (t.action === "refresh") refresh();
			else
				fields.from_date.set_value(
					t.action === "today"
						? span === 7
							? week()
							: now()
						: frappe.datetime.add_days(filters.from_date, t.action === "prev" ? -span : span),
				);
		});
	}
	wrapper.refresh_care = async () => {
		ready = false;
		for (const [key, value] of Object.entries(frappe.route_options || {}))
			if (fields[key]) await fields[key].set_value(value);
		frappe.route_options = null;
		ready = true;
		refresh();
	};
	wrapper.refresh_care();
	$(wrapper).on("show", () => wrapper.refresh_care());
	frappe.realtime.on("list_update", (v) => {
		if (
			$(wrapper).is(":visible") &&
			["Therapy Schedule", "Makeup Session", "Leave Application"].includes(v.doctype)
		)
			refresh();
	});
};
