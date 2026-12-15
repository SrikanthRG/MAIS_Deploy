/**
 * frontend/src/pages/shared/ClassScheduler.jsx
 * Interactive Visual-Occupancy Class Scheduler with All-Faculty Visibility,
 * Date / Week Picker, All-Days View, Authoritative Conflict Detection,
 * and One-Click Free Room & Timing Resolution.
 * Accessible to LECTURER (/lecturer/scheduler) and ACADEMIC_OFFICE (/academic-office/scheduler).
 */
import React, { useState, useEffect, useMemo } from "react";
import {
  Calendar, Clock, Building2, AlertTriangle, CheckCircle2,
  X, Sparkles, Filter, Check, RefreshCw, ShieldAlert
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../context/AuthContext";

const TIME_BLOCKS = [
  "08:00-09:30",
  "09:45-11:15",
  "11:30-13:00",
  "13:30-15:00",
  "15:15-16:45",
  "17:00-18:30",
];

const DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT"];
const DAY_LABELS = {
  MON: "Monday (MON)",
  TUE: "Tuesday (TUE)",
  WED: "Wednesday (WED)",
  THU: "Thursday (THU)",
  FRI: "Friday (FRI)",
  SAT: "Saturday (SAT)",
};

const FACULTY_BADGE_COLORS = {
  FEI: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  EkF: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  SjF: "bg-orange-500/20 text-orange-300 border-orange-500/40",
  TUKE: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40",
};

function dateToDayCode(dateStr) {
  if (!dateStr) return null;
  const parts = dateStr.split("-").map(Number);
  if (parts.length !== 3) return null;
  const d = new Date(parts[0], parts[1] - 1, parts[2]);
  const map = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const code = map[d.getDay()];
  return code === "SUN" ? "MON" : code;
}

export default function ClassScheduler() {
  const { user, role } = useAuth();
  const userRole = (role || user?.role || "").toUpperCase();

  // Catalog State
  const [allocations, setAllocations] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [selectedSemesterId, setSelectedSemesterId] = useState("");
  const [selectedAllocationId, setSelectedAllocationId] = useState("");
  const [slotType, setSlotType] = useState("LECTURE");
  const [selectedDay, setSelectedDay] = useState("MON"); // MON..SAT | ALL
  const [selectedDate, setSelectedDate] = useState(""); // YYYY-MM-DD or ""

  // Filters
  const [facultyFilter, setFacultyFilter] = useState(""); // "" = All Faculties
  const [buildingFilter, setBuildingFilter] = useState("");
  const [roomTypeFilter, setRoomTypeFilter] = useState("");
  const [facilityFilter, setFacilityFilter] = useState("");
  const [minCapacityFilter, setMinCapacityFilter] = useState("");

  // Occupancy Matrix State
  const [matrixData, setMatrixData] = useState(null);
  const [matrixLoading, setMatrixLoading] = useState(false);

  // Recommendations State
  const [recommendations, setRecommendations] = useState(null);
  const [recsLoading, setRecsLoading] = useState(false);

  // Booking Form & Conflict State
  const [bookingSlot, setBookingSlot] = useState(null);
  const [bookingLoading, setBookingLoading] = useState(false);
  const [conflictError, setConflictError] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);
  const [apiError, setApiError] = useState(null);

  // 1. Initial Load: Semesters & Allocations
  useEffect(() => {
    async function initData() {
      setApiError(null);
      const [semResult, allocResult] = await Promise.allSettled([
        apiRequest("/api/academics/semesters"),
        apiRequest(
          selectedSemesterId
            ? `/api/academics/allocations?semester_id=${selectedSemesterId}`
            : "/api/academics/allocations"
        ),
      ]);

      if (semResult.status === "fulfilled") {
        const sRes = semResult.value;
        const sList = Array.isArray(sRes) ? sRes : (sRes?.semesters || []);
        setSemesters(sList);
        const activeSem = sList.find((s) => s.is_active) || sList[0];
        if (activeSem && !selectedSemesterId) {
          setSelectedSemesterId(String(activeSem.id));
        }
      } else {
        setApiError(semResult.reason?.message || "Failed to load academic semesters.");
      }

      if (allocResult.status === "fulfilled") {
        const aRes = allocResult.value;
        const aList = Array.isArray(aRes) ? aRes : (aRes?.allocations || aRes?.courses || []);
        setAllocations(aList);
        if (aList.length > 0) {
          setSelectedAllocationId((prev) => {
            const exists = aList.some((a) => String(a.allocation_id || a.id) === String(prev));
            return exists ? prev : String(aList[0].allocation_id || aList[0].id);
          });
        }
      } else {
        try {
          const fallbackRes = await apiRequest("/api/academics/lecturer/courses");
          const aList = Array.isArray(fallbackRes) ? fallbackRes : (fallbackRes?.allocations || fallbackRes?.courses || []);
          setAllocations(aList);
          if (aList.length > 0) {
            setSelectedAllocationId(String(aList[0].allocation_id || aList[0].id));
          }
        } catch (fbErr) {
          setApiError((prev) => prev || fbErr.message || "Failed to load course allocations.");
        }
      }
    }
    initData();
  }, []);

  // 1b. Reload Allocations when selectedSemesterId changes
  useEffect(() => {
    if (!selectedSemesterId) return;
    async function fetchAllocations() {
      try {
        const allocRes = await apiRequest(`/api/academics/allocations?semester_id=${selectedSemesterId}`).catch(() =>
          apiRequest("/api/academics/lecturer/courses").catch(() => ({ allocations: [] }))
        );
        const aList = Array.isArray(allocRes)
          ? allocRes
          : (allocRes.allocations || allocRes.courses || []);
        setAllocations(aList);
        if (aList.length > 0) {
          const stillValid = aList.some((a) => String(a.allocation_id || a.id) === String(selectedAllocationId));
          if (!stillValid) {
            setSelectedAllocationId(String(aList[0].allocation_id || aList[0].id));
          }
        } else {
          setSelectedAllocationId("");
        }
      } catch (err) {
        setApiError(err.message || "Failed to load allocations for selected semester.");
      }
    }
    fetchAllocations();
  }, [selectedSemesterId]);

  const currentAllocation = useMemo(() => {
    return allocations.find((a) => String(a.allocation_id || a.id) === String(selectedAllocationId));
  }, [allocations, selectedAllocationId]);

  const facultyOptions = useMemo(() => {
    if (matrixData?.faculties?.length > 0) return matrixData.faculties;
    return [
      { code: "FEI", name: "Faculty of Electrical Engineering and Informatics (FEI)" },
      { code: "EkF", name: "Faculty of Economics (EkF)" },
      { code: "SjF", name: "Faculty of Mechanical Engineering (SjF)" },
    ];
  }, [matrixData]);

  // 2. Fetch Visual Occupancy Matrix
  const fetchOccupancy = async () => {
    setMatrixLoading(true);
    try {
      const params = new URLSearchParams({
        day_of_week: selectedDay,
      });
      if (selectedSemesterId) params.append("semester_id", selectedSemesterId);
      if (selectedAllocationId) params.append("allocation_id", selectedAllocationId);
      if (selectedDate) params.append("date", selectedDate);
      if (facultyFilter) params.append("faculty", facultyFilter);
      if (buildingFilter) params.append("building", buildingFilter);
      if (roomTypeFilter) params.append("room_type", roomTypeFilter);
      if (facilityFilter) params.append("facility", facilityFilter);
      if (minCapacityFilter) params.append("min_capacity", minCapacityFilter);

      const res = await apiRequest(`/api/academics/scheduler/occupancy?${params.toString()}`);
      setMatrixData(res);
    } catch (err) {
      setApiError(err.message || "Failed to load room occupancy matrix.");
    } finally {
      setMatrixLoading(false);
    }
  };

  useEffect(() => {
    fetchOccupancy();
  }, [
    selectedSemesterId, selectedDay, selectedDate, selectedAllocationId,
    facultyFilter, buildingFilter, roomTypeFilter, facilityFilter, minCapacityFilter
  ]);

  // 3. Fetch Conflict-Free Recommendations
  const fetchRecommendations = () => {
    if (!selectedAllocationId) {
      setRecommendations(null);
      return;
    }
    setRecsLoading(true);
    const params = new URLSearchParams({
      allocation_id: selectedAllocationId,
      slot_type: slotType,
    });
    if (selectedSemesterId) params.append("semester_id", selectedSemesterId);
    if (selectedDay) params.append("day_of_week", selectedDay);
    if (selectedDate) params.append("date", selectedDate);
    if (facultyFilter) params.append("faculty", facultyFilter);
    if (roomTypeFilter) params.append("room_type", roomTypeFilter);
    if (facilityFilter) params.append("facility", facilityFilter);

    apiRequest(`/api/academics/scheduler/free-options?${params.toString()}`)
      .then((res) => setRecommendations(res))
      .catch((err) => console.error("Failed to fetch suggestions:", err))
      .finally(() => setRecsLoading(false));
  };

  useEffect(() => {
    setConflictError(null);
    setSuccessMessage(null);
    fetchRecommendations();
  }, [
    selectedAllocationId, selectedSemesterId, selectedDay, selectedDate,
    slotType, facultyFilter, roomTypeFilter, facilityFilter
  ]);

  // 4. Select & Book Slot
  const handleSelectSlot = (room, timeBlock, dayCode) => {
    const [start, end] = timeBlock.split("-");
    const targetDay = dayCode || (selectedDay === "ALL" ? "MON" : selectedDay);
    setBookingSlot({
      roomId: room.id,
      roomName: room.name || room.room_number || room.room_code,
      roomCapacity: room.capacity,
      roomFaculty: room.faculty_code || "TUKE",
      dayOfWeek: targetDay,
      startTime: start,
      endTime: end,
    });
    setConflictError(null);
    setSuccessMessage(null);
  };

  const handleBookSubmit = async () => {
    if (!bookingSlot || !selectedAllocationId) return;
    setBookingLoading(true);
    setConflictError(null);
    setSuccessMessage(null);

    try {
      const payload = {
        allocation_id: Number(selectedAllocationId),
        room_id: Number(bookingSlot.roomId),
        day_of_week: bookingSlot.dayOfWeek,
        start_time: bookingSlot.startTime,
        end_time: bookingSlot.endTime,
        slot_type: slotType,
      };
      if (selectedDate) {
        payload.specific_date = selectedDate;
      }

      const res = await apiRequest("/api/academics/scheduler/book", {
        method: "POST",
        body: payload,
      });

      setSuccessMessage(
        `${res.message || "Class scheduled successfully!"} (${bookingSlot.dayOfWeek} ${bookingSlot.startTime}–${bookingSlot.endTime} in ${bookingSlot.roomName})`
      );
      setBookingSlot(null);
      fetchOccupancy();
      fetchRecommendations();
    } catch (err) {
      if (err.status === 409 && err.details) {
        setConflictError(err.details);
      } else {
        setConflictError({
          conflict_type: "BOOKING_FAILED",
          reason: err.message || "Failed to schedule class slot.",
          message: err.message || "Failed to schedule class slot.",
          suggested_free_rooms: [],
          suggested_free_timings: [],
        });
      }
    } finally {
      setBookingLoading(false);
    }
  };

  // Cell Badge Renderer
  const getCellBadge = (cell, room, dayKey) => {
    const occ = cell.occupant;
    const facCode = occ?.faculty_code || room.faculty_code || "TUKE";
    const facBadgeCls = FACULTY_BADGE_COLORS[facCode] || FACULTY_BADGE_COLORS.TUKE;

    switch (cell.status) {
      case "FREE":
        return (
          <button
            type="button"
            onClick={() => handleSelectSlot(room, cell.time_block, dayKey)}
            title={`Free & Bookable in ${room.room_number || room.room_code} (${dayKey} ${cell.time_block})`}
            className="w-full h-14 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/25 border border-emerald-500/35 text-emerald-300 font-semibold text-xs flex flex-col items-center justify-center transition-all group"
          >
            <span className="group-hover:scale-105">FREE</span>
            <span className="text-[10px] text-emerald-400/80 font-normal">Click to Book</span>
          </button>
        );
      case "OCCUPIED_CLASS":
        return (
          <div
            title={cell.reason || `${occ?.course_code} (${facCode})`}
            className="w-full h-14 p-1.5 rounded-lg bg-rose-500/15 border border-rose-500/35 text-rose-200 text-xs flex flex-col justify-between overflow-hidden"
          >
            <div className="flex items-center justify-between gap-1">
              <span className="font-bold truncate text-[11px]">{occ?.course_code}</span>
              <span className={`px-1 py-0.2 rounded text-[9px] font-bold border shrink-0 ${facBadgeCls}`}>
                {facCode}
              </span>
            </div>
            <div className="text-[10px] text-rose-300/85 truncate">
              {occ?.slot_type} &bull; {occ?.lecturer_name}
            </div>
          </div>
        );
      case "OCCUPIED_EXAM":
        return (
          <div
            title={cell.reason || `[EXAM] ${occ?.course_code} (${facCode})`}
            className="w-full h-14 p-1.5 rounded-lg bg-purple-500/20 border border-purple-500/45 text-purple-200 text-xs flex flex-col justify-between overflow-hidden"
          >
            <div className="flex items-center justify-between gap-1">
              <span className="font-bold text-purple-100 truncate text-[11px]">[EXAM] {occ?.course_code}</span>
              <span className={`px-1 py-0.2 rounded text-[9px] font-bold border shrink-0 ${facBadgeCls}`}>
                {facCode}
              </span>
            </div>
            <div className="text-[10px] text-purple-300/85 truncate">
              {occ?.date || `${occ?.start_time}–${occ?.end_time}`}
            </div>
          </div>
        );
      case "LECTURER_CONFLICT":
        return (
          <div
            title={cell.reason || "Lecturer already scheduled at this time"}
            className="w-full h-14 p-1 rounded-lg bg-amber-500/15 border border-amber-500/35 text-amber-300 text-[11px] flex flex-col items-center justify-center text-center font-medium"
          >
            <span>Lecturer Busy</span>
            <span className="text-[9px] text-amber-400/80">Clash</span>
          </div>
        );
      case "GROUP_CONFLICT":
        return (
          <div
            title={cell.reason || "Enrolled student cohort has another class at this time"}
            className="w-full h-14 p-1 rounded-lg bg-orange-500/15 border border-orange-500/35 text-orange-300 text-[11px] flex flex-col items-center justify-center text-center font-medium"
          >
            <span>Cohort Busy</span>
            <span className="text-[9px] text-orange-400/80">Student Clash</span>
          </div>
        );
      case "CAPACITY_TOO_SMALL":
        return (
          <div
            title={cell.reason || "Room capacity smaller than enrolled count"}
            className="w-full h-14 rounded-lg bg-slate-800/60 border border-slate-700/50 text-slate-400 text-[11px] flex items-center justify-center text-center"
          >
            Too Small ({room.capacity})
          </div>
        );
      default:
        return null;
    }
  };

  const daysToRender = useMemo(() => {
    if (!matrixData?.matrix) return [];
    if (selectedDay === "ALL") {
      return DAYS.filter((d) => Array.isArray(matrixData.matrix[d]));
    }
    return matrixData.matrix[selectedDay] ? [selectedDay] : [];
  }, [matrixData, selectedDay]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto px-4 py-6">
      {/* ── Page Header ──────────────────────────────────────────────────────── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded text-xs font-semibold bg-indigo-500/20 text-indigo-400 border border-indigo-500/30">
              TUKE MAIS 2.0
            </span>
            <span className="text-slate-400 text-xs">Institution-Wide Visual Scheduler</span>
          </div>
          <h1 className="text-2xl font-bold text-white mt-1">Class & Room Occupancy Scheduler</h1>
          <p className="text-sm text-slate-400">
            All-faculty live occupancy across 50 campus rooms (FEI, EkF, SjF) with conflict-free booking & recommendations.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            fetchOccupancy();
            fetchRecommendations();
          }}
          className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm border border-slate-700 transition"
        >
          <RefreshCw className={`w-4 h-4 ${matrixLoading ? "animate-spin" : ""}`} />
          Refresh Occupancy
        </button>
      </div>

      {/* ── Visible Error Banner ──────────────────────────────────────────────── */}
      {apiError && (
        <div className="p-4 rounded-xl bg-rose-500/15 border border-rose-500/40 flex items-center justify-between text-rose-200 shadow-lg">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
            <div>
              <span className="font-semibold block text-sm text-rose-100">Unable to load scheduler data</span>
              <span className="text-xs text-rose-300/90">{apiError}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              setApiError(null);
              fetchOccupancy();
            }}
            className="px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-100 border border-rose-500/30 text-xs font-semibold transition"
          >
            Retry
          </button>
        </div>
      )}

      {/* ── Top Control & Selector Bar ────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow-sm space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {/* Allocation / Course Selector */}
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Select Course Allocation to Schedule *
            </label>
            <select
              value={selectedAllocationId}
              onChange={(e) => setSelectedAllocationId(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
            >
              <option value="">-- Choose Course Allocation --</option>
              {allocations.map((a) => {
                const allocId = a.allocation_id || a.id;
                const code = a.course_code || a.course?.code || "";
                const title = a.course_title || a.course?.title || "";
                const credits = a.credits || a.course?.credits || "";
                const room = a.room_number || (typeof a.room === "string" ? a.room : a.room?.room_number) || "N/A";
                return (
                  <option key={allocId} value={allocId}>
                    {code} — {title} ({credits ? `${credits} ECTS • ` : ""}Sec {a.section} • Room {room})
                  </option>
                );
              })}
            </select>
            {currentAllocation && (
              <div className="mt-1 flex items-center gap-3 text-xs text-slate-400">
                <span>Lecturer: <strong className="text-slate-200">{currentAllocation.lecturer_name || currentAllocation.lecturer?.full_name || "Assigned Faculty"}</strong></span>
                <span>Enrolled Students: <strong className="text-indigo-400">{currentAllocation.enrolled_count ?? currentAllocation.enrollments?.length ?? 0}</strong></span>
              </div>
            )}
          </div>

          {/* Semester Selector */}
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Semester</label>
            <select
              value={selectedSemesterId}
              onChange={(e) => setSelectedSemesterId(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
            >
              {semesters.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} {s.is_active ? "(Active)" : ""}
                </option>
              ))}
            </select>
          </div>

          {/* Slot Type */}
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Session Type</label>
            <select
              value={slotType}
              onChange={(e) => setSlotType(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
            >
              <option value="LECTURE">Lecture (Auditorium/Hall)</option>
              <option value="LAB">Laboratory Session (Lab)</option>
              <option value="SEMINAR">Seminar / Discussion</option>
            </select>
          </div>
        </div>

        {/* Date Picker, Day Selector & Multi-Faculty / Room Filters */}
        <div className="pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            {/* Day of Week Tabs + ALL */}
            <div className="flex items-center gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800">
              {DAYS.map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setSelectedDay(d)}
                  className={`px-2.5 py-1.5 rounded-md text-xs font-medium transition ${
                    selectedDay === d
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-900"
                  }`}
                >
                  {d}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setSelectedDay("ALL")}
                className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition ${
                  selectedDay === "ALL"
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-indigo-300 hover:text-white hover:bg-slate-900"
                }`}
              >
                ALL
              </button>
            </div>

            {/* Specific Date / Week Picker */}
            <div className="flex items-center gap-1.5 bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1 text-xs">
              <Calendar className="w-3.5 h-3.5 text-indigo-400" />
              <span className="text-slate-400">Date:</span>
              <input
                type="date"
                value={selectedDate}
                onChange={(e) => {
                  const val = e.target.value;
                  setSelectedDate(val);
                  const wd = dateToDayCode(val);
                  if (wd) setSelectedDay(wd);
                }}
                className="bg-transparent text-slate-200 focus:outline-none text-xs"
              />
              {selectedDate && (
                <button
                  type="button"
                  onClick={() => setSelectedDate("")}
                  title="Clear specific date filter"
                  className="text-slate-400 hover:text-white ml-1"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Faculty & Room Filters Bar */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-400 flex items-center gap-1">
              <Filter className="w-3.5 h-3.5" /> Filters:
            </span>

            {/* Faculty Filter (Default: All Faculties) */}
            <select
              value={facultyFilter}
              onChange={(e) => setFacultyFilter(e.target.value)}
              className="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-slate-200"
            >
              <option value="">All Faculties (50 Rooms)</option>
              {facultyOptions.map((f) => (
                <option key={f.code} value={f.code}>
                  {f.code} — {f.name}
                </option>
              ))}
            </select>

            {/* Building Filter */}
            <select
              value={buildingFilter}
              onChange={(e) => setBuildingFilter(e.target.value)}
              className="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-slate-200"
            >
              <option value="">All Buildings</option>
              <option value="AULA-MAIN">AULA-MAIN</option>
              <option value="PK2">PK2 (Informatics)</option>
              <option value="PK6">PK6 (Systems)</option>
              <option value="L9">L9 (SjF Campus)</option>
              <option value="BN32">BN32 (FEI Central)</option>
              <option value="N9">N9 (EkF Economics)</option>
              <option value="UVP-TECHNICOM">UVP-TECHNICOM</option>
            </select>

            {/* Room Type */}
            <select
              value={roomTypeFilter}
              onChange={(e) => setRoomTypeFilter(e.target.value)}
              className="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-slate-200"
            >
              <option value="">All Room Types</option>
              <option value="AUDITORIUM">Auditorium (160–300)</option>
              <option value="LECTURE_HALL">Lecture Hall (100–150)</option>
              <option value="COMPUTER_LAB">Computer Lab (25–40)</option>
              <option value="HARDWARE_LAB">Hardware/Robotics Lab</option>
              <option value="SEMINAR_ROOM">Seminar Room (25–35)</option>
              <option value="STUDY_STUDIO">Study Studio (15–20)</option>
            </select>

            {/* Min Capacity */}
            <select
              aria-label="Minimum Room Capacity"
              value={minCapacityFilter}
              onChange={(e) => setMinCapacityFilter(e.target.value)}
              className="bg-slate-900 text-slate-100 border border-slate-700 rounded-lg px-3 py-2 text-xs cursor-pointer focus:outline-none focus:border-indigo-500"
            >
              <option value="" className="bg-slate-900 text-slate-100">Any Seats</option>
              <option value="20" className="bg-slate-900 text-slate-100">20+ Seats</option>
              <option value="30" className="bg-slate-900 text-slate-100">30+ Seats</option>
              <option value="50" className="bg-slate-900 text-slate-100">50+ Seats</option>
              <option value="100" className="bg-slate-900 text-slate-100">100+ Seats</option>
              <option value="150" className="bg-slate-900 text-slate-100">150+ Seats</option>
            </select>
          </div>
        </div>
      </div>

      {/* ── Conflict & Success Banners ────────────────────────────────────────── */}
      {successMessage && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between text-emerald-300">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            <span className="text-sm font-medium">{successMessage}</span>
          </div>
          <button type="button" onClick={() => setSuccessMessage(null)} className="text-emerald-400 hover:text-emerald-200">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {conflictError && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 space-y-3">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-rose-400 shrink-0" />
              <div>
                <h4 className="text-sm font-semibold text-rose-200">
                  Scheduling Conflict Detected: {conflictError.conflict_type}
                </h4>
                <p className="text-xs text-rose-300 mt-0.5">
                  {conflictError.reason || conflictError.message}
                </p>
              </div>
            </div>
            <button type="button" onClick={() => setConflictError(null)} className="text-rose-400 hover:text-rose-200">
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* One-Click Free Rooms */}
          {conflictError.suggested_free_rooms?.length > 0 && (
            <div className="pt-2 border-t border-rose-500/20">
              <span className="text-xs font-semibold text-rose-200 block mb-2">
                One-Click Resolution — Switch to Available Free Room:
              </span>
              <div className="flex flex-wrap gap-2">
                {conflictError.suggested_free_rooms.map((rm) => (
                  <button
                    key={rm.id}
                    type="button"
                    onClick={() => {
                      setBookingSlot((prev) => ({
                        ...(prev || {
                          dayOfWeek: selectedDay === "ALL" ? "MON" : selectedDay,
                          startTime: "08:00",
                          endTime: "09:30",
                        }),
                        roomId: rm.id,
                        roomName: rm.name || rm.room_number || rm.room_code,
                        roomCapacity: rm.capacity,
                        roomFaculty: rm.faculty_code || "TUKE",
                      }));
                      setConflictError(null);
                    }}
                    className="px-3 py-1 rounded bg-rose-950/80 hover:bg-emerald-950/80 border border-rose-500/40 hover:border-emerald-500/40 text-xs text-rose-200 hover:text-emerald-300 flex items-center gap-1.5 transition"
                  >
                    <Check className="w-3.5 h-3.5 text-emerald-400" />
                    {rm.name || rm.room_number} ({rm.faculty_code || rm.building}, {rm.capacity} seats)
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* One-Click Free Timings */}
          {conflictError.suggested_free_timings?.length > 0 && (
            <div className="pt-2 border-t border-rose-500/20">
              <span className="text-xs font-semibold text-rose-200 block mb-2">
                One-Click Resolution — Switch to Available Free Timing:
              </span>
              <div className="flex flex-wrap gap-2">
                {conflictError.suggested_free_timings.map((tm) => (
                  <button
                    key={`${tm.day_of_week}-${tm.time_block}`}
                    type="button"
                    onClick={() => {
                      setSelectedDay(tm.day_of_week);
                      setBookingSlot((prev) =>
                        prev
                          ? {
                              ...prev,
                              dayOfWeek: tm.day_of_week,
                              startTime: tm.start_time,
                              endTime: tm.end_time,
                            }
                          : null
                      );
                      setConflictError(null);
                    }}
                    className="px-3 py-1 rounded bg-slate-900 hover:bg-emerald-950/80 border border-rose-500/30 hover:border-emerald-500/40 text-xs text-rose-200 hover:text-emerald-300 flex items-center gap-1.5 transition"
                  >
                    <Clock className="w-3 h-3 text-emerald-400" />
                    {tm.label || `${tm.day_of_week} ${tm.start_time}–${tm.end_time}`}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Active Booking Confirmation Card ───────────────────────────────────── */}
      {bookingSlot && (
        <div className="p-4 rounded-xl bg-indigo-950/40 border border-indigo-500/30 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-lg bg-indigo-500/20 text-indigo-400">
              <Calendar className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs uppercase font-semibold tracking-wider text-indigo-400">
                Confirm Class Booking
              </span>
              <h3 className="text-base font-bold text-white">
                {currentAllocation?.course_code || currentAllocation?.course?.code} &bull; {bookingSlot.dayOfWeek} {bookingSlot.startTime}–{bookingSlot.endTime}
                {selectedDate ? ` (${selectedDate})` : ""}
              </h3>
              <p className="text-xs text-slate-400">
                Target Room: <strong className="text-slate-200">{bookingSlot.roomName}</strong> ({bookingSlot.roomFaculty} &bull; {bookingSlot.roomCapacity} seats) &bull; Type: <span className="text-indigo-300">{slotType}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setBookingSlot(null)}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm transition"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleBookSubmit}
              disabled={bookingLoading}
              className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm transition flex items-center gap-2 shadow-lg shadow-indigo-600/20"
            >
              {bookingLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
              Confirm & Book Slot
            </button>
          </div>
        </div>
      )}

      {/* ── Layout Grid: Recommendations Sidebar + Occupancy Matrix ────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left Column: Recommendations Panel */}
        <div className="lg:col-span-1 space-y-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-indigo-400" />
                <h3 className="font-semibold text-white text-sm">Recommended Options</h3>
              </div>
              {recsLoading && <RefreshCw className="w-3.5 h-3.5 text-slate-400 animate-spin" />}
            </div>

            {/* Free Timings Badges */}
            <div>
              <span className="text-[11px] font-medium text-slate-400 uppercase tracking-wider block mb-1.5">
                Available Free Timings ({selectedDay})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {recommendations?.free_timings?.length > 0 ? (
                  recommendations.free_timings.map((t) => (
                    <button
                      key={`${t.day_of_week}-${t.time_block}`}
                      type="button"
                      onClick={() => setSelectedDay(t.day_of_week)}
                      className="px-2 py-1 rounded bg-slate-950 hover:bg-indigo-950/60 border border-slate-800 hover:border-indigo-500/40 text-slate-300 text-xs font-mono transition"
                    >
                      {selectedDay === "ALL" ? `${t.day_of_week} ` : ""}{t.start_time}–{t.end_time}
                    </button>
                  ))
                ) : (
                  <span className="text-xs text-slate-500 italic">No conflict-free slots on {selectedDay}</span>
                )}
              </div>
            </div>

            {/* Recommended Pairs Cards */}
            <div className="space-y-2">
              <span className="text-[11px] font-medium text-slate-400 uppercase tracking-wider block">
                Top Conflict-Free Rooms
              </span>
              {recommendations?.recommended_pairs?.length > 0 ? (
                <div className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
                  {recommendations.recommended_pairs.slice(0, 10).map((pair) => {
                    const rm = pair.room;
                    const facBadge = FACULTY_BADGE_COLORS[rm.faculty_code] || FACULTY_BADGE_COLORS.TUKE;
                    return (
                      <div
                        key={`${rm.id}-${pair.day_of_week}-${pair.time_block}`}
                        className="p-2.5 rounded-lg bg-slate-950 border border-slate-800/80 hover:border-indigo-500/50 transition cursor-pointer group"
                        onClick={() => handleSelectSlot(rm, pair.time_block, pair.day_of_week)}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-semibold text-xs text-slate-200 group-hover:text-indigo-400 transition truncate">
                            {rm.name || rm.room_number}
                          </span>
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/10 text-indigo-300 shrink-0">
                            {pair.day_of_week} {pair.time_block}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-1 flex items-center justify-between">
                          <span className="flex items-center gap-1.5">
                            <span className={`px-1 rounded text-[9px] font-bold border ${facBadge}`}>
                              {rm.faculty_code || "TUKE"}
                            </span>
                            <span>{rm.building}</span>
                          </span>
                          <span className="text-slate-500">{rm.capacity} seats</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="p-4 rounded-lg bg-slate-950 text-center text-xs text-slate-500">
                  Select a course allocation to view optimal room matches.
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Visual Occupancy Matrix Grid */}
        <div className="lg:col-span-3 space-y-4">
          {/* Legend */}
          <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400 px-1">
            <span className="font-semibold text-slate-300">Legend:</span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded bg-emerald-500/20 border border-emerald-500/40" /> Free &amp; Bookable
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded bg-rose-500/20 border border-rose-500/40" /> Class Occupied
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded bg-purple-500/30 border border-purple-500/50" /> Exam Scheduled
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded bg-amber-500/20 border border-amber-500/40" /> Lecturer / Cohort Clash
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded bg-slate-800 border border-slate-700" /> Too Small
            </span>
          </div>

          {/* Matrix Tables (Single Day or All Days MON-SAT) */}
          {daysToRender.length > 0 ? (
            daysToRender.map((dayKey) => {
              const currentRooms = matrixData?.matrix?.[dayKey] || [];
              return (
                <div key={dayKey} className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden shadow-sm">
                  {selectedDay === "ALL" && (
                    <div className="px-4 py-2 bg-slate-950/90 border-b border-slate-800 flex items-center justify-between">
                      <span className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
                        {DAY_LABELS[dayKey] || dayKey}
                      </span>
                      <span className="text-[11px] text-slate-400">{currentRooms.length} rooms</span>
                    </div>
                  )}
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse min-w-[780px]">
                      <thead>
                        <tr className="bg-slate-950 border-b border-slate-800 text-slate-400 text-xs">
                          <th className="py-3 px-4 font-semibold w-52">
                            Campus Room ({currentRooms.length} Shown)
                          </th>
                          {TIME_BLOCKS.map((tb) => (
                            <th key={tb} className="py-3 px-2 text-center font-mono font-medium text-xs">
                              {tb}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {currentRooms.length > 0 ? (
                          currentRooms.map((row) => {
                            const rm = row.room;
                            const rmFacBadge = FACULTY_BADGE_COLORS[rm.faculty_code] || FACULTY_BADGE_COLORS.TUKE;
                            return (
                              <tr key={`${dayKey}-${rm.id}`} className="hover:bg-slate-950/40 transition">
                                <td className="py-2 px-4">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-semibold text-xs text-white truncate">
                                      {rm.name || rm.room_number || rm.room_code}
                                    </span>
                                    <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold border shrink-0 ${rmFacBadge}`}>
                                      {rm.faculty_code || "TUKE"}
                                    </span>
                                  </div>
                                  <div className="text-[11px] text-slate-400 flex items-center gap-2 mt-0.5">
                                    <span>{rm.building}</span>
                                    <span>&bull;</span>
                                    <span className="text-indigo-400">{rm.capacity} seats</span>
                                  </div>
                                  <div className="text-[10px] text-slate-500 truncate max-w-[180px]">
                                    {rm.room_type}
                                  </div>
                                </td>

                                {row.slots.map((cell) => (
                                  <td key={cell.time_block} className="py-1 px-1.5 w-32 align-middle">
                                    {getCellBadge(cell, rm, dayKey)}
                                  </td>
                                ))}
                              </tr>
                            );
                          })
                        ) : (
                          <tr>
                            <td colSpan={7} className="py-8 text-center text-slate-500 text-sm">
                              No campus rooms match the selected filters.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="bg-slate-900 border border-slate-800 rounded-xl py-10 text-center text-slate-500 text-sm">
              {matrixLoading ? "Loading live occupancy matrix..." : "No campus rooms match the selected filters."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
