/**
 * frontend/src/components/TukeWeeklyTimetable.jsx
 * Google Calendar / Outlook Week View Weekly Timetable Grid:
 * - Horizontal Axis (Top Header Columns = Weekdays): 88px "Time" gutter + grid-cols-5 (or grid-cols-6 if Saturday has events)
 * - Vertical Axis (Left Gutter = Hours 07:00 down to 20:00): 13 hour rows at 64px per hour (832px total height)
 * - Proportional vertical positioning:
 *     top = ((startMinutes - 420) / 60) * 64
 *     height = Math.max(((endMinutes - startMinutes) / 60) * 64, 48)
 * - Side-by-side overlap lane splitting inside each weekday column
 */
import React, { useState, useMemo } from "react";
import { Printer, Download, MapPin, Clock, User, BookOpen, X } from "lucide-react";

export const HOUR_START = 7; // 07:00
export const HOUR_END = 20; // 20:00
export const HOUR_HEIGHT_PX = 64;
export const TOTAL_HOURS = HOUR_END - HOUR_START; // 13 hours
export const TOTAL_GRID_HEIGHT = TOTAL_HOURS * HOUR_HEIGHT_PX; // 832px

export const HOURS_AXIS = Array.from({ length: TOTAL_HOURS }, (_, idx) => {
  const hour = HOUR_START + idx;
  return {
    hour,
    label: `${String(hour).padStart(2, "0")}:00`,
  };
});

export const TUKE_DAYS = [
  { key: "MON", code: "MON", sk: "Pondelok", en: "Monday", offset: 0 },
  { key: "TUE", code: "TUE", sk: "Utorok", en: "Tuesday", offset: 1 },
  { key: "WED", code: "WED", sk: "Streda", en: "Wednesday", offset: 2 },
  { key: "THU", code: "THU", sk: "Štvrtok", en: "Thursday", offset: 3 },
  { key: "FRI", code: "FRI", sk: "Piatok", en: "Friday", offset: 4 },
  { key: "SAT", code: "SAT", sk: "Sobota", en: "Saturday", offset: 5 },
];

const SHORT_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function toMinutes(t, fallback = 540) {
  if (!t) return fallback;
  const parts = String(t).trim().split(":");
  const h = parseInt(parts[0], 10);
  const m = parseInt(parts[1], 10);
  if (isNaN(h)) return fallback;
  return h * 60 + (isNaN(m) ? 0 : m);
}

function getMondayOfWeek(dateStr) {
  if (!dateStr) return null;
  const parts = String(dateStr).split("-").map(Number);
  if (parts.length !== 3 || parts.some(isNaN)) return null;
  const d = new Date(parts[0], parts[1] - 1, parts[2]);
  const day = d.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diff);
  return d;
}

function formatShortDate(mondayDate, offset) {
  if (!mondayDate) return null;
  const d = new Date(mondayDate);
  d.setDate(mondayDate.getDate() + offset);
  return `${SHORT_MONTHS[d.getMonth()]} ${d.getDate()}`;
}

/**
 * Computes proportional pixel top/height and non-overlapping horizontal lane splits
 * for all events in a single weekday column.
 */
function layoutDayEvents(dayEvents) {
  const minBound = HOUR_START * 60; // 420
  const maxBound = HOUR_END * 60; // 1200

  const items = dayEvents.map((ev, idx) => {
    const rawStart = toMinutes(ev.start_time, 9 * 60);
    const rawEnd = Math.max(rawStart + 15, toMinutes(ev.end_time, rawStart + 90));
    const startMin = Math.max(minBound, Math.min(maxBound - 30, rawStart));
    const endMin = Math.min(maxBound, Math.max(startMin + 30, rawEnd));

    const top = ((startMin - minBound) / 60) * HOUR_HEIGHT_PX;
    const height = Math.max(((endMin - startMin) / 60) * HOUR_HEIGHT_PX, 48);

    // Visual end in minutes accounts for minimum 48px card height so compact cards don't overlap text
    const effectiveEndMin = Math.max(endMin, startMin + Math.ceil((height / HOUR_HEIGHT_PX) * 60));

    return {
      ev,
      idx,
      startMin,
      endMin,
      effectiveEndMin,
      top,
      height,
      lane: 0,
      overlapGroupSize: 1,
    };
  });

  items.sort((a, b) => a.startMin - b.startMin || (b.effectiveEndMin - b.startMin) - (a.effectiveEndMin - a.startMin));

  // Build connected overlap clusters
  const clusters = [];
  let currentCluster = [];
  let clusterMaxEnd = -1;

  for (const item of items) {
    if (currentCluster.length === 0 || item.startMin < clusterMaxEnd) {
      currentCluster.push(item);
      clusterMaxEnd = Math.max(clusterMaxEnd, item.effectiveEndMin);
    } else {
      clusters.push(currentCluster);
      currentCluster = [item];
      clusterMaxEnd = item.effectiveEndMin;
    }
  }
  if (currentCluster.length > 0) clusters.push(currentCluster);

  for (const cluster of clusters) {
    const laneEnds = [];
    for (const item of cluster) {
      let placed = false;
      for (let l = 0; l < laneEnds.length; l++) {
        if (item.startMin >= laneEnds[l]) {
          item.lane = l;
          laneEnds[l] = item.effectiveEndMin;
          placed = true;
          break;
        }
      }
      if (!placed) {
        item.lane = laneEnds.length;
        laneEnds.push(item.effectiveEndMin);
      }
    }
    const groupSize = Math.max(1, laneEnds.length);
    for (const item of cluster) {
      item.overlapGroupSize = groupSize;
    }
  }

  return items;
}

function getEventStyle(ev) {
  const rawType = (ev.slot_type || ev.event_type || "LECTURE").toUpperCase();
  if (rawType === "EXAM") {
    return {
      typeLabel: "EXAM",
      cardClass: "bg-amber-950/80 border-amber-500/50 border-l-4 border-l-amber-400 text-amber-50 hover:border-amber-300",
      badgeClass: "bg-amber-500/25 text-amber-200 border border-amber-500/40",
    };
  }
  if (rawType === "LAB") {
    return {
      typeLabel: "LAB",
      cardClass: "bg-emerald-950/75 border-emerald-500/50 border-l-4 border-l-emerald-400 text-emerald-50 hover:border-emerald-300",
      badgeClass: "bg-emerald-500/25 text-emerald-200 border border-emerald-500/40",
    };
  }
  if (rawType === "EXERCISE" || rawType === "TUTORIAL" || rawType === "SEMINAR") {
    return {
      typeLabel: rawType,
      cardClass: "bg-cyan-950/75 border-cyan-500/50 border-l-4 border-l-cyan-400 text-cyan-50 hover:border-cyan-300",
      badgeClass: "bg-cyan-500/25 text-cyan-200 border border-cyan-500/40",
    };
  }
  return {
    typeLabel: "LECTURE",
    cardClass: "bg-indigo-950/80 border-indigo-500/50 border-l-4 border-l-indigo-400 text-indigo-50 hover:border-indigo-300",
    badgeClass: "bg-indigo-500/25 text-indigo-200 border border-indigo-500/40",
  };
}

export default function TukeWeeklyTimetable({
  events = [],
  weekStart = "",
  programName = "TUKE Study Programme",
  studyYear = "Academic Year 2026/2027",
  semesterCode = "2026-WT",
  dateRange = "2026-09-21 – 2027-01-22",
  onExportIcs,
  onRoomClick,
}) {
  const [selectedEvent, setSelectedEvent] = useState(null);

  const mondayDate = useMemo(() => {
    if (weekStart) return getMondayOfWeek(weekStart);
    if (events.length > 0 && events[0].date) return getMondayOfWeek(events[0].date);
    return getMondayOfWeek("2026-09-21");
  }, [weekStart, events]);

  // Group events by day of week (MON..SAT)
  const { eventsByDay, hasSaturdayEvents } = useMemo(() => {
    const grouped = { MON: [], TUE: [], WED: [], THU: [], FRI: [], SAT: [] };
    let hasSat = false;

    events.forEach((ev) => {
      let dayKey = ev.day_of_week;
      if (!dayKey && ev.date) {
        const parts = String(ev.date).split("-").map(Number);
        const d = new Date(parts[0], parts[1] - 1, parts[2]);
        const map = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
        dayKey = map[d.getDay()];
      }
      if (dayKey && grouped[dayKey]) {
        grouped[dayKey].push(ev);
        if (dayKey === "SAT") hasSat = true;
      }
    });

    return { eventsByDay: grouped, hasSaturdayEvents: hasSat };
  }, [events]);

  const activeDays = useMemo(
    () => (hasSaturdayEvents ? TUKE_DAYS : TUKE_DAYS.slice(0, 5)),
    [hasSaturdayEvents]
  );

  const weekdayGridClass = activeDays.length === 6 ? "grid-cols-6" : "grid-cols-5";

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden shadow-2xl print:bg-white print:border-black print:shadow-none">
      {/* ── Top Banner ──────────────────────────────────────────────────────── */}
      <div className="p-4 sm:p-5 bg-gradient-to-r from-slate-950 via-slate-900 to-indigo-950/40 border-b border-slate-800 flex flex-wrap items-center justify-between gap-4 print:border-black print:bg-none">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 print:border-black print:text-black">
              TUKE WEEKLY TIMETABLE
            </span>
            <span className="text-xs text-slate-400 print:text-gray-700">
              Technická univerzita v Košiciach
            </span>
          </div>
          <h2 className="text-lg sm:text-xl font-bold text-white mt-1 print:text-black">
            {programName} &bull; <span className="text-indigo-300 font-normal print:text-black">{studyYear}</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5 print:text-gray-600">
            Semester: <strong className="text-slate-200 print:text-black">{semesterCode}</strong> &bull; {dateRange}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <button
            type="button"
            onClick={() => window.print()}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700 hover:border-slate-600 transition"
          >
            <Printer className="w-3.5 h-3.5 text-slate-300" />
            <span>Print Timetable</span>
          </button>
          {onExportIcs && (
            <button
              type="button"
              onClick={onExportIcs}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white shadow-md shadow-indigo-600/30 transition"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export .ics</span>
            </button>
          )}
        </div>
      </div>

      {/* ── Google Calendar / Outlook Week View (Horizontal Weekdays x Vertical 07:00–20:00) ─ */}
      <div className="overflow-x-auto">
        <div className={activeDays.length === 6 ? "min-w-[1020px]" : "min-w-[880px]"}>
          {/* Top Header Row: Fixed 88px "Time" gutter + Equal-width Weekday Columns */}
          <div
            className="grid grid-cols-[88px_minmax(0,1fr)] bg-slate-950 border-b border-slate-800 text-center text-xs font-medium text-slate-300 print:border-black print:bg-gray-100 print:text-black"
          >
            <div className="sticky left-0 z-20 bg-slate-950 px-2 py-3 font-bold text-slate-200 border-r border-slate-800 flex items-center justify-center print:border-black print:bg-gray-100">
              <span>Time</span>
            </div>

            <div className={`grid ${weekdayGridClass}`}>
              {activeDays.map((day) => {
                const dateLabel = formatShortDate(mondayDate, day.offset);
                const count = (eventsByDay[day.code] || []).length;
                return (
                  <div
                    key={day.code}
                    className="p-2.5 border-r border-slate-800/80 last:border-r-0 flex flex-col items-center justify-center print:border-black"
                  >
                    <div className="font-bold text-xs sm:text-sm text-white print:text-black">
                      {day.en} <span className="text-indigo-300 font-medium print:text-gray-700">({day.sk})</span>
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      {dateLabel && (
                        <span className="text-[11px] font-mono text-slate-400 print:text-gray-600">
                          {dateLabel}
                        </span>
                      )}
                      {count > 0 && (
                        <span className="px-1.5 py-0 rounded-full text-[9px] font-bold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 print:hidden">
                          {count}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Grid Body: Left 07:00–20:00 Gutter + Proportional Weekday Event Columns (832px) */}
          <div className="grid grid-cols-[88px_minmax(0,1fr)]">
            {/* Left Vertical Time Axis (13 hours * 64px = 832px) */}
            <div className="sticky left-0 z-10 h-[832px] bg-slate-950 border-r border-slate-800 flex flex-col print:border-black print:bg-white">
              {HOURS_AXIS.map((hr) => (
                <div
                  key={hr.hour}
                  className="h-[64px] px-2 pt-1 border-b border-slate-800/80 flex items-start justify-center text-[11px] font-mono text-slate-400 print:border-gray-400 print:text-black"
                >
                  <span>{hr.label}</span>
                </div>
              ))}
            </div>

            {/* Weekday Columns */}
            <div className={`grid h-[832px] ${weekdayGridClass}`}>
              {activeDays.map((day) => {
                const laidOut = layoutDayEvents(eventsByDay[day.code] || []);
                const maxLanes = laidOut.reduce((m, x) => Math.max(m, x.overlapGroupSize), 1);
                const needsInnerScroll = maxLanes > 4;

                return (
                  <div
                    key={day.code}
                    className="relative h-[832px] border-r border-slate-800/70 last:border-r-0 bg-slate-900/30 overflow-x-auto print:border-black print:overflow-visible"
                  >
                    <div
                      className="relative h-full"
                      style={{ minWidth: needsInnerScroll ? `${maxLanes * 115}px` : "100%" }}
                    >
                      {/* Hour & Half-Hour Gridlines */}
                      {HOURS_AXIS.map((hr) => (
                        <div
                          key={hr.hour}
                          className="relative h-[64px] border-b border-slate-800/60 print:border-gray-300"
                        >
                          <div className="absolute top-[32px] inset-x-0 border-t border-dashed border-slate-800/35 pointer-events-none print:border-gray-200" />
                        </div>
                      ))}

                      {/* Event Cards */}
                      {laidOut.map((item) => {
                        const { ev, idx, top, height, lane, overlapGroupSize } = item;
                        const style = getEventStyle(ev);
                        const rm = typeof ev.room === "object" && ev.room !== null ? ev.room : {};
                        const roomDisplay = ev.room_number || rm.room_number || rm.room_code || (typeof ev.room === "string" ? ev.room : "TBA");
                        const buildingDisplay = ev.building || rm.building || "Campus";
                        const courseTitle = ev.course_title || ev.title || "Course Session";
                        const widthPct = 100 / overlapGroupSize;
                        const leftPct = lane * widthPct;

                        return (
                          <div
                            key={ev.id || `${day.code}-${idx}`}
                            role="button"
                            tabIndex={0}
                            onClick={() => setSelectedEvent({ ev, rm, roomDisplay, buildingDisplay, style })}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                setSelectedEvent({ ev, rm, roomDisplay, buildingDisplay, style });
                              }
                            }}
                            title={`${ev.course_code || ""} — ${courseTitle} (${ev.start_time}–${ev.end_time}) • ${roomDisplay} (${buildingDisplay}) • ${ev.lecturer_name || "Faculty"}`}
                            style={{
                              top: `${top}px`,
                              height: `${height}px`,
                              left: `calc(${leftPct}% + 2px)`,
                              width: `calc(${widthPct}% - 4px)`,
                            }}
                            className={`absolute rounded-lg border px-2 py-1.5 flex flex-col justify-between shadow-md overflow-hidden cursor-pointer transition hover:z-20 hover:shadow-xl ${style.cardClass} print:border-black print:bg-white print:text-black`}
                          >
                            <div className="min-w-0 space-y-0.5">
                              <div className="flex items-center justify-between gap-1">
                                <span className="font-mono font-bold text-[10px] tracking-wide truncate">
                                  {ev.course_code || ev.code}
                                </span>
                                <div className="flex items-center gap-1 shrink-0">
                                  {style.typeLabel !== "EXAM" && ev.is_compulsory !== undefined && (
                                    <span className={`px-1 py-0 rounded text-[8px] font-bold uppercase ${ev.is_compulsory ? "bg-emerald-500/25 text-emerald-200 border border-emerald-500/40" : "bg-sky-500/25 text-sky-200 border border-sky-500/40"} print:border-black print:text-black`}>
                                      {ev.is_compulsory ? "CORE" : "ELEC"}
                                    </span>
                                  )}
                                  <span className={`px-1 py-0 rounded text-[8px] font-bold uppercase ${style.badgeClass} print:border-black print:text-black`}>
                                    {style.typeLabel}
                                  </span>
                                </div>
                              </div>
                              <div className="font-bold text-[11px] leading-tight text-white truncate print:text-black">
                                {courseTitle}
                              </div>
                              <div className="text-[10px] font-mono text-slate-300 truncate print:text-gray-700">
                                {ev.start_time}–{ev.end_time}
                              </div>
                            </div>

                            {height >= 64 && (
                              <div className="pt-1 border-t border-white/10 space-y-0.5 min-w-0 print:border-gray-300">
                                <div className="text-[10px] text-indigo-200 font-semibold truncate flex items-center gap-1 print:text-black">
                                  <MapPin className="w-2.5 h-2.5 shrink-0" />
                                  <span className="truncate">{roomDisplay} &bull; {buildingDisplay}</span>
                                </div>
                                {height >= 84 && (
                                  <div className="text-[9px] text-slate-300 truncate print:text-gray-700">
                                    {ev.lecturer_name || "TUKE Faculty"}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* ── Legend Footer ───────────────────────────────────────────────────── */}
      <div className="p-3 bg-slate-950/60 border-t border-slate-800 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400 print:border-black print:bg-white print:text-black">
        <div className="flex flex-wrap items-center gap-4">
          <span className="font-medium text-slate-300">Legend:</span>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-indigo-500/40 border-l-4 border-l-indigo-400" />
            <span>Lecture</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-emerald-500/40 border-l-4 border-l-emerald-400" />
            <span>Lab</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-cyan-500/40 border-l-4 border-l-cyan-400" />
            <span>Exercise / Seminar</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-amber-500/40 border-l-4 border-l-amber-400" />
            <span>Exam</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="px-1 rounded text-[9px] font-bold bg-emerald-500/25 text-emerald-200 border border-emerald-500/40">CORE</span>
            <span className="px-1 rounded text-[9px] font-bold bg-sky-500/25 text-sky-200 border border-sky-500/40">ELEC</span>
          </div>
        </div>
        <div className="text-[11px] text-slate-500 print:hidden">
          Click any block for full room & lecturer details &bull; 07:00–20:00 timeline
        </div>
      </div>

      {/* ── Event Detail Popover Modal ──────────────────────────────────────── */}
      {selectedEvent && (
        <div
          className="fixed inset-0 bg-slate-950/75 backdrop-blur-sm z-50 flex items-center justify-center p-4 print:hidden"
          onClick={() => setSelectedEvent(null)}
        >
          <div
            className="bg-slate-900 border border-slate-700 rounded-2xl p-5 max-w-md w-full shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-indigo-400">
                    {selectedEvent.ev.course_code}
                  </span>
                  {selectedEvent.ev.is_compulsory !== undefined && (
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${selectedEvent.ev.is_compulsory ? "bg-emerald-500/25 text-emerald-200 border border-emerald-500/40" : "bg-sky-500/25 text-sky-200 border border-sky-500/40"}`}>
                      {selectedEvent.ev.is_compulsory ? "CORE" : "ELECTIVE"}
                    </span>
                  )}
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${selectedEvent.style.badgeClass}`}>
                    {selectedEvent.style.typeLabel}
                  </span>
                </div>
                <h3 className="text-base font-bold text-white mt-1">
                  {selectedEvent.ev.course_title || selectedEvent.ev.title}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="p-1 text-slate-400 hover:text-white rounded-lg hover:bg-slate-800 transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2.5 text-xs text-slate-300">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-indigo-400 shrink-0" />
                <span>
                  {selectedEvent.ev.date || selectedEvent.ev.day_of_week} &bull;{" "}
                  <strong className="text-white font-mono">
                    {selectedEvent.ev.start_time}–{selectedEvent.ev.end_time}
                  </strong>
                </span>
              </div>
              <div className="flex items-center gap-2">
                <MapPin className="w-4 h-4 text-emerald-400 shrink-0" />
                <span>
                  Room <strong className="text-white">{selectedEvent.roomDisplay}</strong> ({selectedEvent.buildingDisplay})
                  {selectedEvent.rm?.capacity ? ` • ${selectedEvent.rm.capacity} seats` : ""}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <User className="w-4 h-4 text-sky-400 shrink-0" />
                <span>{selectedEvent.ev.lecturer_name || "TUKE Faculty"}</span>
              </div>
              {selectedEvent.ev.degree_code && (
                <div className="flex items-center gap-2">
                  <BookOpen className="w-4 h-4 text-amber-400 shrink-0" />
                  <span>
                    Programme: <strong className="text-white">{selectedEvent.ev.degree_code}</strong>{" "}
                    {selectedEvent.ev.degree_name ? `(${selectedEvent.ev.degree_name})` : ""}
                  </span>
                </div>
              )}
              {selectedEvent.ev.enrolled_count !== undefined && selectedEvent.ev.enrolled_count !== null && (
                <div className="flex items-center gap-2">
                  <User className="w-4 h-4 text-emerald-400 shrink-0" />
                  <span>
                    Enrolled Students: <strong className="text-white">{selectedEvent.ev.enrolled_count}</strong>
                  </span>
                </div>
              )}
            </div>

            {onRoomClick && selectedEvent.rm && (
              <div className="pt-2 border-t border-slate-800 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const rm = selectedEvent.rm;
                    setSelectedEvent(null);
                    onRoomClick(rm);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition"
                >
                  Inspect Room Equipment
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
