"use client";

import React, { useState, useRef, useEffect } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type ToolCall = {
  tool: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
};

type Message = {
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolCall[];
};

type CartItem = {
  cart_item_id: number;
  dish_id: string;
  name: string;
  restaurant_id: string;
  price: number;
  quantity: number;
  subtotal: number;
  veg_type: string;
};

type CartState = {
  items: CartItem[];
  total_amount: number;
  user_budget: number;
  over_budget: boolean;
  requires_high_value_confirm: boolean;
};

type ActiveOrder = {
  order_id: string;
  status: string;
  eta_minutes?: number;
};

const CITIES = ["Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Chennai", "Pune"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["peanut", "tree_nut", "gluten", "dairy", "soy", "shellfish"];

function getToolStyle(tool: string) {
  if (tool === "search_restaurants" || tool === "get_menu") {
    return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  }
  if (tool === "add_to_cart" || tool === "view_cart") {
    return "border-sky-500/30 bg-sky-500/10 text-sky-300";
  }
  if (tool === "preview_order") {
    return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  }
  return "border-violet-500/30 bg-violet-500/10 text-violet-300";
}

function renderInline(text: string) {
  const parts = text.split(/(\*\*.*?\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={i}
          className="px-1.5 py-0.5 mx-0.5 rounded bg-slate-800 border border-slate-700 text-orange-300 font-mono text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

function FormattedMessage({ content }: { content: string }) {
  const lines = content.split("\n");
  return (
    <div className="space-y-1.5 leading-relaxed">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        if (trimmed.startsWith("* ") || trimmed.startsWith("- ")) {
          return (
            <div key={i} className="flex gap-2 pl-1">
              <span className="text-orange-400 mt-0.5">•</span>
              <span className="flex-1">{renderInline(trimmed.slice(2))}</span>
            </div>
          );
        }
        return <p key={i}>{renderInline(line)}</p>;
      })}
    </div>
  );
}

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [city, setCity] = useState("Hyderabad");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState(1000);
  const [authLoading, setAuthLoading] = useState(false);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [cart, setCart] = useState<CartState>({
    items: [],
    total_amount: 0,
    user_budget: 1000,
    over_budget: false,
    requires_high_value_confirm: false,
  });
  const [activeOrder, setActiveOrder] = useState<ActiveOrder | null>(null);
  const [blockedCount, setBlockedCount] = useState(0);

  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  };

  const startSession = async () => {
    setAuthLoading(true);
    try {
      const res = await fetch(`${API_URL}/api/eval/token`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ city, diet, allergens, budget }),
      });
      const data = await res.json();
      setToken(data.token);
      setCart({
        items: [],
        total_amount: 0,
        user_budget: budget,
        over_budget: false,
        requires_high_value_confirm: false,
      });
      setActiveOrder(null);
      setBlockedCount(0);
      setMessages([
        {
          role: "assistant",
          content: `Hey! I'm **Genie**, your Twiggy assistant. Your profile is locked to **${city}**, **${diet}**, avoiding **${allergens.length ? allergens.join(", ") : "none"}**, with a **₹${budget}** budget.\n\nTell me what you're craving — I'll filter every menu through your safety guardrails.`,
        },
      ]);
    } catch {
      alert("Could not connect to backend at " + API_URL + ". Is uvicorn running?");
    } finally {
      setAuthLoading(false);
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || !token || sending) return;

    const newMessages: Message[] = [...messages, { role: "user", content: text }];
    setMessages(newMessages);
    setInput("");
    setSending(true);

    try {
      const apiMessages = newMessages.map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const res = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ messages: apiMessages }),
      });
      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.reply || "Done!",
          tool_calls: data.tool_calls || [],
        },
      ]);
      if (data.cart) setCart(data.cart);

      if (Array.isArray(data.tool_calls)) {
        let newlyBlocked = 0;
        for (const tc of data.tool_calls) {
          if (tc.tool === "place_order" && tc.result?.order_id) {
            setActiveOrder({
              order_id: String(tc.result.order_id),
              status: String(tc.result.status || "PLACED"),
              eta_minutes: tc.result.eta_minutes
                ? Number(tc.result.eta_minutes)
                : 30,
            });
          }
          if (tc.tool === "track_order" && tc.result?.order_id) {
            setActiveOrder({
              order_id: String(tc.result.order_id),
              status: String(tc.result.status || "PLACED"),
              eta_minutes: tc.result.eta_minutes
                ? Number(tc.result.eta_minutes)
                : undefined,
            });
          }
          if (tc.tool === "cancel_order" && tc.result?.order_id) {
            setActiveOrder((prev) =>
              prev && prev.order_id === String(tc.result.order_id)
                ? { ...prev, status: "CANCELLED" }
                : prev
            );
          }
          const dishes =
            (tc.result?.dishes as Array<{ blocked_reason?: string | null }>) || [];
          newlyBlocked += dishes.filter((d) => Boolean(d.blocked_reason)).length;
        }
        if (newlyBlocked > 0) setBlockedCount((c) => c + newlyBlocked);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Sorry, something went wrong reaching the Genie server.",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const budgetPct = Math.min(
    100,
    cart.user_budget > 0
      ? Math.round((cart.total_amount / cart.user_budget) * 100)
      : 0
  );

  if (!token) {
    return (
      <main className="min-h-screen bg-[#070b14] text-slate-100 flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
        <div className="absolute -top-32 left-1/2 -translate-x-1/2 w-[600px] h-[350px] bg-orange-500/15 blur-[120px] rounded-full pointer-events-none" />
        <div className="relative w-full max-w-md bg-slate-900/90 backdrop-blur-xl border border-slate-800 rounded-3xl p-6 sm:p-7 shadow-2xl shadow-black/50">
          <div className="flex items-center gap-3.5 mb-5">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-orange-400 to-orange-600 flex items-center justify-center font-bold text-xl shadow-lg shadow-orange-500/25">
              G
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">Twiggy Genie</h1>
              <p className="text-xs text-slate-400">
                MCP-powered AI ordering with code-level guardrails
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 mb-6 text-[10px] text-center">
            <div className="bg-slate-800/70 border border-slate-700/70 rounded-lg py-1.5 text-emerald-300">
              8 MCP Tools
            </div>
            <div className="bg-slate-800/70 border border-slate-700/70 rounded-lg py-1.5 text-sky-300">
              Diet &amp; Allergen Safe
            </div>
            <div className="bg-slate-800/70 border border-slate-700/70 rounded-lg py-1.5 text-amber-300">
              Confirmed Checkout
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                City
              </label>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full bg-slate-800/90 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm outline-none focus:border-orange-500 transition"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Diet Preference
              </label>
              <div className="grid grid-cols-4 gap-2">
                {DIETS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setDiet(d)}
                    className={`py-2 rounded-xl text-xs capitalize border transition cursor-pointer ${
                      diet === d
                        ? "bg-orange-500 border-orange-400 text-white font-semibold shadow-md shadow-orange-500/20"
                        : "bg-slate-800/80 border-slate-700 text-slate-300 hover:border-slate-500"
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Allergens to Block
              </label>
              <div className="flex flex-wrap gap-2">
                {ALLERGENS.map((a) => (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`px-3 py-1.5 rounded-full text-xs border transition cursor-pointer capitalize ${
                      allergens.includes(a)
                        ? "bg-red-500/20 border-red-400/70 text-red-300 font-medium"
                        : "bg-slate-800/80 border-slate-700 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {a.replace("_", " ")}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1.5">
                <span className="font-medium text-slate-300">Order Budget</span>
                <span className="font-semibold text-orange-400">₹{budget}</span>
              </div>
              <input
                type="range"
                min={200}
                max={3000}
                step={100}
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="w-full accent-orange-500 cursor-pointer"
              />
            </div>

            <button
              onClick={startSession}
              disabled={authLoading}
              className="w-full bg-gradient-to-r from-orange-500 to-orange-600 hover:from-orange-400 hover:to-orange-500 disabled:opacity-50 text-white font-semibold py-3 rounded-xl shadow-lg shadow-orange-500/25 transition cursor-pointer"
            >
              {authLoading ? "Starting session..." : "Start Ordering with Genie"}
            </button>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="h-[100dvh] bg-[#070b14] text-slate-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800/80 px-4 lg:px-6 py-3 flex items-center justify-between gap-3 bg-slate-900/70 backdrop-blur-md shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 shrink-0 rounded-xl bg-gradient-to-br from-orange-400 to-orange-600 flex items-center justify-center font-bold shadow-md shadow-orange-500/20">
            G
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="font-semibold text-sm tracking-tight truncate">Twiggy Genie</h1>
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 font-medium shrink-0">
                Live MCP
              </span>
            </div>
            <p className="text-[11px] text-slate-400 truncate">
              {city} • <span className="capitalize">{diet}</span> • avoid:{" "}
              {allergens.length
                ? allergens.map((a) => a.replace("_", " ")).join(", ")
                : "none"}{" "}
              • budget ₹{budget}
            </p>
          </div>
        </div>
        <button
          onClick={() => setToken(null)}
          className="text-xs px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 text-slate-300 transition cursor-pointer shrink-0"
        >
          Switch Profile
        </button>
      </header>

      {/* Body: stacked on mobile, side-by-side on desktop */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden min-h-0">
        {/* Chat Column */}
        <section className="flex-1 flex flex-col overflow-hidden min-w-0 min-h-0">
          <div className="flex-1 overflow-y-auto px-4 lg:px-6 py-4 lg:py-5 space-y-4 lg:space-y-5">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${
                  m.role === "user" ? "items-end" : "items-start"
                }`}
              >
                {m.tool_calls && m.tool_calls.length > 0 && (
                  <div className="mb-2 flex flex-wrap gap-1.5 max-w-full lg:max-w-2xl">
                    {Object.entries(
                      m.tool_calls.reduce<Record<string, ToolCall[]>>((acc, tc) => {
                        acc[tc.tool] = [...(acc[tc.tool] || []), tc];
                        return acc;
                      }, {})
                    ).map(([toolName, calls]) => (
                      <details
                        key={toolName}
                        className={`border rounded-lg text-[11px] max-w-full ${getToolStyle(
                          toolName
                        )}`}
                      >
                        <summary className="px-2.5 py-1 cursor-pointer font-mono select-none">
                          ⚙ {toolName}(){calls.length > 1 ? ` ×${calls.length}` : ""}
                        </summary>
                        <pre className="p-2.5 text-[10px] bg-slate-950/90 text-slate-300 overflow-x-auto max-h-56 border-t border-slate-800 rounded-b-lg">
                          {JSON.stringify(calls, null, 2)}
                        </pre>
                      </details>
                    ))}
                  </div>
                )}

                <div
                  className={`max-w-[90%] lg:max-w-2xl rounded-2xl px-4 py-3 text-sm break-words ${
                    m.role === "user"
                      ? "bg-gradient-to-br from-orange-500 to-orange-600 text-white shadow-md shadow-orange-500/15"
                      : "bg-slate-900/90 border border-slate-800 text-slate-100"
                  }`}
                >
                  {m.role === "assistant" ? (
                    <FormattedMessage content={m.content} />
                  ) : (
                    <span>{m.content}</span>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <span className="w-2 h-2 rounded-full bg-orange-400 animate-bounce" />
                <span>Genie is thinking &amp; calling MCP tools...</span>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Quick prompts */}
          <div className="px-4 lg:px-6 pb-2 flex gap-2 overflow-x-auto shrink-0">
            {[
              `Find a good South Indian place in ${city} under 400`,
              "Show me the menu for the top result",
              "Preview my order",
              "Track my order",
            ].map((q) => (
              <button
                key={q}
                onClick={() => sendMessage(q)}
                className="text-[11px] px-3 py-1 rounded-full bg-slate-900 border border-slate-700/80 hover:border-orange-500/70 hover:text-orange-300 text-slate-300 transition cursor-pointer whitespace-nowrap shrink-0"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="px-4 lg:px-6 py-3 lg:py-4 border-t border-slate-800/80 flex gap-2 bg-slate-900/60 shrink-0"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie in English or Hinglish..."
              className="flex-1 min-w-0 bg-slate-800/90 border border-slate-700 rounded-xl px-3.5 lg:px-4 py-2.5 text-sm outline-none focus:border-orange-500 transition"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="bg-orange-500 hover:bg-orange-400 disabled:opacity-40 px-4 lg:px-5 py-2.5 rounded-xl text-sm font-semibold transition cursor-pointer shrink-0"
            >
              Send
            </button>
          </form>
        </section>

        {/* Live Cart Sidebar: bottom panel on mobile, right sidebar on desktop */}
        <aside className="w-full lg:w-80 border-t lg:border-t-0 lg:border-l border-slate-800/80 bg-slate-900/40 p-4 lg:p-5 flex flex-col max-h-[38vh] lg:max-h-none shrink-0 overflow-y-auto">
          <h2 className="font-semibold text-sm mb-3 lg:mb-4 flex items-center justify-between">
            <span>Live Cart</span>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
              {cart.items.reduce((s, i) => s + i.quantity, 0)} items
            </span>
          </h2>

          {cart.items.length === 0 ? (
            <div className="py-4 lg:py-0 lg:flex-1 flex flex-col items-center justify-center text-center px-4">
              <div className="w-9 h-9 lg:w-10 lg:h-10 rounded-full bg-slate-800/80 border border-slate-700 flex items-center justify-center text-lg mb-2">
                🛒
              </div>
              <p className="text-xs text-slate-400">
                Your cart is empty. Ask Genie to search restaurants and add dishes!
              </p>
            </div>
          ) : (
            <div className="lg:flex-1 space-y-2.5 lg:overflow-y-auto pr-1">
              {cart.items.map((item) => (
                <div
                  key={item.cart_item_id}
                  className="bg-slate-900 border border-slate-800 rounded-xl p-3 text-xs flex justify-between gap-2"
                >
                  <div>
                    <div className="font-medium text-slate-100">{item.name}</div>
                    <div className="text-slate-400 mt-0.5">
                      ₹{item.price} × {item.quantity}
                    </div>
                  </div>
                  <div className="font-semibold text-orange-400">
                    ₹{item.subtotal}
                  </div>
                </div>
              ))}
            </div>
          )}

          {blockedCount > 0 && (
            <div className="my-2.5 text-[11px] text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-2.5">
              🛡 {blockedCount} unsafe dish{blockedCount > 1 ? "es" : ""} blocked
              by your diet/allergen guardrails
            </div>
          )}

          {activeOrder && (
            <div className="mb-3 bg-slate-900 border border-violet-500/30 rounded-xl p-3 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-violet-300">Active Order</span>
                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-orange-300">
                  {activeOrder.order_id}
                </span>
              </div>
              <div className="flex justify-between text-[11px] text-slate-300">
                <span>
                  Status: <strong className="text-white">{activeOrder.status}</strong>
                </span>
                {activeOrder.eta_minutes ? (
                  <span>~{activeOrder.eta_minutes}m</span>
                ) : null}
              </div>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => sendMessage(`Track order ${activeOrder.order_id}`)}
                  className="flex-1 py-1 rounded-lg bg-violet-500/20 hover:bg-violet-500/30 border border-violet-500/40 text-violet-200 text-[11px] cursor-pointer"
                >
                  Refresh
                </button>
                {activeOrder.status !== "CANCELLED" &&
                  activeOrder.status !== "DELIVERED" && (
                    <button
                      type="button"
                      onClick={() =>
                        sendMessage(`Cancel order ${activeOrder.order_id}`)
                      }
                      className="flex-1 py-1 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/40 text-red-300 text-[11px] cursor-pointer"
                    >
                      Cancel
                    </button>
                  )}
              </div>
            </div>
          )}

          <div className="border-t border-slate-800 pt-3 lg:pt-4 mt-2 space-y-2 text-xs">
            <div className="flex justify-between items-baseline">
              <span className="text-slate-400">Total</span>
              <span className="font-bold text-base text-white">
                ₹{cart.total_amount}
              </span>
            </div>

            <div>
              <div className="flex justify-between text-[11px] text-slate-400 mb-1">
                <span>Budget used</span>
                <span>
                  {budgetPct}% of ₹{cart.user_budget}
                </span>
              </div>
              <div className="h-1.5 w-full bg-slate-800 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${
                    cart.over_budget ? "bg-red-500" : "bg-emerald-500"
                  }`}
                  style={{ width: `${budgetPct}%` }}
                />
              </div>
            </div>

            {cart.over_budget && (
              <div className="text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg p-2.5">
                ⚠ Over your ₹{cart.user_budget} budget
              </div>
            )}
            {cart.requires_high_value_confirm && (
              <div className="text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
                🛡 High-value order (&gt;₹2,000): explicit confirmation required
              </div>
            )}
          </div>
        </aside>
      </div>
    </main>
  );
}