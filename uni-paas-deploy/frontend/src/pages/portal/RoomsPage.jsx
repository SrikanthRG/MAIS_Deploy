/**
 * frontend/src/pages/portal/RoomsPage.jsx
 * TUKE MAIS Campus Room Directory with Basic Data & Equipment Tabs
 * Displays the 30 Constant Rooms across PK2, PK6, L9, BN32, and N9.
 */
import React, { useState, useEffect } from "react";
import {
  Building2, Search, Filter, Monitor, Mic, CheckCircle2,
  Tv, Cpu, Shield, Layers, Users
} from "lucide-react";
import { apiRequest } from "../../api/client";

export default function RoomsPage() {
  const [rooms, setRooms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState("basic"); // "basic" | "equipment"
  const [buildingFilter, setBuildingFilter] = useState("ALL");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [search, setSearch] = useState("");

  useEffect(() => {
    fetchRooms();
  }, [buildingFilter, typeFilter]);

  const fetchRooms = async () => {
    setLoading(true);
    try {
      const q = new URLSearchParams();
      if (buildingFilter !== "ALL") q.append("building", buildingFilter);
      if (typeFilter !== "ALL") q.append("room_type", typeFilter);
      const res = await apiRequest(`/api/academics/public/rooms?${q.toString()}`, { skipAuthRedirect: true });
      setRooms(res.rooms || []);
    } catch {
      // Quiet fail
    } finally {
      setLoading(false);
    }
  };

  const filteredRooms = rooms.filter((r) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (
      (r.room_code || "").toLowerCase().includes(s) ||
      (r.name || "").toLowerCase().includes(s) ||
      (r.building || "").toLowerCase().includes(s)
    );
  });

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 text-[11px] font-bold rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                CAMPUS INFRASTRUCTURE
              </span>
              <h1 className="text-xl font-bold text-white tracking-wide">University Rooms & Labs</h1>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              30 Standardized Teaching Venues across Park Komenského, Letná, Boženy Němcovej & Vysokoškolská
            </p>
          </div>

          {/* Tab Selector */}
          <div className="flex bg-slate-800 p-1 rounded-xl border border-slate-700">
            <button
              onClick={() => setActiveTab("basic")}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition ${
                activeTab === "basic" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Basic Data
            </button>
            <button
              onClick={() => setActiveTab("equipment")}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition ${
                activeTab === "equipment" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Equipment & Specs
            </button>
          </div>
        </div>

        {/* Filters */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Search Room</label>
            <div className="relative">
              <input
                type="text"
                placeholder="Search by code or name..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg pl-8 pr-3 py-1.5 focus:outline-none focus:border-indigo-500"
              />
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Building</label>
            <select
              value={buildingFilter}
              onChange={(e) => setBuildingFilter(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All Campus Buildings</option>
              <option value="PK2">PK2 - Park Komenského 2</option>
              <option value="PK6">PK6 - Park Komenského 6</option>
              <option value="L9">L9 - Letná 9 Main Campus</option>
              <option value="BN32">BN32 - Boženy Němcovej 32</option>
              <option value="N9">N9 - Vysokoškolská 4</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400 mb-1">Room Type</label>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="w-full bg-slate-800 border border-slate-700 text-xs text-slate-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All Room Types</option>
              <option value="LECTURE_HALL">Lecture Halls</option>
              <option value="COMPUTER_LAB">Computer Labs</option>
              <option value="SEMINAR_ROOM">Seminar Rooms</option>
            </select>
          </div>
        </div>
      </div>

      {/* Grid of 30 Rooms */}
      {loading ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-400">
          <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs">Loading rooms list...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredRooms.map((room) => {
            const eqList = Array.isArray(room.equipment) ? room.equipment : [];
            return (
              <div
                key={room.id}
                className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-xl p-5 shadow-lg transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between">
                    <div>
                      <span className="font-mono text-sm font-bold text-indigo-400">{room.room_code}</span>
                      <h3 className="text-xs font-semibold text-white mt-0.5">{room.name}</h3>
                    </div>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                      {room.building}
                    </span>
                  </div>

                  {activeTab === "basic" ? (
                    <div className="mt-4 space-y-2 text-xs">
                      <div className="flex justify-between text-slate-400">
                        <span>Room Type:</span>
                        <span className="text-slate-200 font-medium">{room.room_type}</span>
                      </div>
                      <div className="flex justify-between text-slate-400">
                        <span>Seating Capacity:</span>
                        <span className="text-indigo-300 font-bold">{room.capacity} seats</span>
                      </div>
                      <div className="flex justify-between text-slate-400">
                        <span>Building Wing:</span>
                        <span className="text-slate-200">{room.building} Block</span>
                      </div>
                    </div>
                  ) : (
                    /* Equipment & Specs Tab */
                    <div className="mt-4 space-y-2 text-xs">
                      <div className="text-[11px] font-semibold text-slate-400 mb-1">Installed Equipment:</div>
                      <div className="flex flex-wrap gap-1.5">
                        {eqList.length === 0 ? (
                          <span className="text-slate-500 italic text-[11px]">Standard whiteboard</span>
                        ) : (
                          eqList.map((eq, i) => (
                            <span
                              key={i}
                              className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded bg-indigo-950/60 border border-indigo-800/40 text-indigo-300"
                            >
                              <CheckCircle2 className="w-3 h-3 text-indigo-400" />
                              {eq}
                            </span>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-500">
                  <span className="flex items-center gap-1">
                    <Users className="w-3.5 h-3.5 text-slate-400" />
                    <span>Max {room.capacity} students</span>
                  </span>
                  <span className="text-emerald-400 font-medium">Available</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
