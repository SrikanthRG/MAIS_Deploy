/**
 * frontend/src/components/SchedulerModal.jsx
 * Lecturer Class & Exam Scheduler Modal with Automated Conflict Detection & Free Room Suggestions.
 */
import React, { useState, useEffect } from "react";
import {
  Calendar, Clock, Building2, AlertTriangle, CheckCircle,
  X, Layers, BookOpen, ChevronRight, Sparkles
} from "lucide-react";
import { apiRequest } from "../api/client";

export default function SchedulerModal({ isOpen, onClose, onScheduled }) {
  const [scheduleType, setScheduleType] = useState("class"); // "class" | "exam"
  const [allocations, setAllocations] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [loadingInit, setLoadingInit] = useState(false);

  // Form State
  const [allocationId, setAllocationId] = useState("");
  const [slotType, setSlotType] = useState("LECTURE");
  const [dayOfWeek, setDayOfWeek] = useState("MON");
  const [examDate, setExamDate] = useState("2027-01-15");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("10:30");
  const [roomId, setRoomId] = useState("");
  const [examType, setExamType] = useState("END_SEMESTER");

  // Conflict / Status State
  const [submitting, setSubmitting] = useState(false);
  const [errorObj, setErrorObj] = useState(null); // { error, conflict_type, message, suggested_free_rooms }
  const [successMsg, setSuccessMsg] = useState(null);

  useEffect(() => {
    if (!isOpen) return;
    setLoadingInit(true);
    setErrorObj(null);
    setSuccessMsg(null);

    Promise.all([
      apiRequest("/api/academics/lecturer/courses").catch(() => ({ allocations: [] })),
      apiRequest("/api/academics/rooms").catch(() => ({ rooms: [] })),
    ])
      .then(([allocRes, roomRes]) => {
        const allocs = allocRes.allocations || [];
        setAllocations(allocs);
        if (allocs.length > 0) setAllocationId(allocs[0].id);

        const rList = roomRes.rooms || [];
        setRooms(rList);
        if (rList.length > 0) setRoomId(rList[0].id);
      })
      .finally(() => setLoadingInit(false));
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorObj(null);
    setSuccessMsg(null);

    const selectedRoom = rooms.find((r) => String(r.id) === String(roomId));
    const roomCode = selectedRoom ? selectedRoom.room_code : "PK2-101";

    try {
      if (scheduleType === "class") {
        const payload = {
          allocation_id: Number(allocationId),
          room_id: Number(roomId),
          room: roomCode,
          day_of_week: dayOfWeek,
          start_time: startTime,
          end_time: endTime,
          slot_type: slotType,
        };
        const res = await apiRequest("/api/academics/lecturer/schedule", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMsg(`Class scheduled successfully in ${roomCode}!`);
        if (onScheduled) onScheduled(res.slot);
      } else {
        const payload = {
          allocation_id: Number(allocationId),
          room_id: Number(roomId),
          room: roomCode,
          exam_date: examDate,
          start_time: startTime,
          end_time: endTime,
          exam_type: examType,
        };
        const res = await apiRequest("/api/exams/lecturer/schedule", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMsg(`Exam scheduled successfully in ${roomCode}!`);
        if (onScheduled) onScheduled(res.schedule);
      }
    } catch (err) {
      // Handle 409 conflict with suggested_free_rooms or 422
      if (err.data) {
        setErrorObj(err.data);
      } else {
        setErrorObj({
          error: "ERROR",
          message: err.message || "Failed to schedule slot.",
          suggested_free_rooms: [],
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSelectSuggestedRoom = (room) => {
    setRoomId(room.id);
    setErrorObj(null);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
      <div className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 overflow-y-auto max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 pb-4 mb-4">
          <div className="flex items-center gap-2">
            <span className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <Calendar className="w-5 h-5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-white">Lecturer Timetable Scheduler</h2>
              <p className="text-xs text-slate-400">Class & Exam Session Reservation with Real-Time Conflict Blockers</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Schedule Type Toggle */}
        <div className="grid grid-cols-2 gap-2 p-1 bg-slate-800/80 rounded-xl border border-slate-700/80 mb-5">
          <button
            type="button"
            onClick={() => { setScheduleType("class"); setErrorObj(null); }}
            className={`py-2 text-xs font-semibold rounded-lg transition ${
              scheduleType === "class" ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/30" : "text-slate-400 hover:text-white"
            }`}
          >
            Weekly Class (Lecture / Lab / Seminar)
          </button>
          <button
            type="button"
            onClick={() => { setScheduleType("exam"); setErrorObj(null); }}
            className={`py-2 text-xs font-semibold rounded-lg transition ${
              scheduleType === "exam" ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/30" : "text-slate-400 hover:text-white"
            }`}
          >
            Exam Session (WT: Jan/Feb • ST: May/Jun)
          </button>
        </div>

        {/* Conflict Alert Box with Suggested Free Rooms */}
        {errorObj && (
          <div className="mb-5 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs space-y-3">
            <div className="flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <div className="font-bold text-rose-300">
                  {errorObj.conflict_type ? `Conflict Detected: ${errorObj.conflict_type}` : "Scheduling Conflict"}
                </div>
                <div className="text-[11px] text-rose-200/90 mt-0.5">{errorObj.message}</div>
              </div>
            </div>

            {/* Render Suggested Free Rooms */}
            {errorObj.suggested_free_rooms?.length > 0 && (
              <div className="pt-2 border-t border-rose-500/20">
                <div className="text-[11px] font-semibold text-rose-300 flex items-center gap-1 mb-2">
                  <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                  <span>Suggested Free Rooms (Click to Select):</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {errorObj.suggested_free_rooms.map((room) => (
                    <button
                      key={room.id}
                      type="button"
                      onClick={() => handleSelectSuggestedRoom(room)}
                      className="p-2.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-indigo-400 text-left transition flex items-center justify-between group"
                    >
                      <div>
                        <div className="font-bold text-white text-xs group-hover:text-indigo-300">
                          {room.room_code}
                        </div>
                        <div className="text-[10px] text-slate-400">
                          {room.building} • Cap: {room.capacity} seats
                        </div>
                      </div>
                      <ChevronRight className="w-4 h-4 text-slate-500 group-hover:text-indigo-400" />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {successMsg && (
          <div className="mb-5 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
            <CheckCircle className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        {/* Scheduling Form */}
        <form onSubmit={handleSubmit} className="space-y-4 text-xs">
          {/* Allocation */}
          <div>
            <label className="block text-slate-400 mb-1 font-medium">Course Allocation</label>
            <select
              value={allocationId}
              onChange={(e) => setAllocationId(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
            >
              {allocations.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.course_code || a.code} - {a.course_title || a.title} (Sec {a.section})
                </option>
              ))}
            </select>
          </div>

          {scheduleType === "class" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1 font-medium">Session Type</label>
                <select
                  value={slotType}
                  onChange={(e) => setSlotType(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                >
                  <option value="LECTURE">Lecture</option>
                  <option value="LAB">Computer Lab</option>
                  <option value="SEMINAR">Seminar</option>
                  <option value="TUTORIAL">Tutorial</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-medium">Day of Week</label>
                <select
                  value={dayOfWeek}
                  onChange={(e) => setDayOfWeek(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                >
                  <option value="MON">Monday</option>
                  <option value="TUE">Tuesday</option>
                  <option value="WED">Wednesday</option>
                  <option value="THU">Thursday</option>
                  <option value="FRI">Friday</option>
                  <option value="SAT">Saturday</option>
                </select>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1 font-medium">Exam Type</label>
                <select
                  value={examType}
                  onChange={(e) => setExamType(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                >
                  <option value="END_SEMESTER">End-Semester Final Exam</option>
                  <option value="MID_SEMESTER">Mid-Semester Assessment</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-medium">
                  Exam Date <span className="text-amber-400 font-normal">(WT: Jan/Feb • ST: May/Jun)</span>
                </label>
                <input
                  type="date"
                  value={examDate}
                  onChange={(e) => setExamDate(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
                />
              </div>
            </div>
          )}

          {/* Time & Room */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-slate-400 mb-1 font-medium">Start Time</label>
              <input
                type="text"
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                placeholder="09:00"
                className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label className="block text-slate-400 mb-1 font-medium">End Time</label>
              <input
                type="text"
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                placeholder="10:30"
                className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label className="block text-slate-400 mb-1 font-medium">Room Selection (30 Venues)</label>
              <select
                value={roomId}
                onChange={(e) => setRoomId(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 text-slate-200 rounded-lg p-2.5 focus:outline-none focus:border-indigo-500"
              >
                {rooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.room_code} ({r.building} • Cap: {r.capacity})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="pt-4 flex justify-end gap-3 border-t border-slate-800">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1.5 shadow-lg shadow-indigo-600/30 disabled:opacity-50"
            >
              {submitting ? "Checking Conflicts..." : "Schedule Session"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
