import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Users,
  Plus,
  ArrowUpRight,
  ArrowRight,
  CalendarDays,
  Headphones,
  ShieldCheck,
  CarFront,
  AudioLines,
  PhoneCall,
  X,
  ChevronLeft,
  ChevronRight,
  LockKeyhole,
  UserRound,
} from "lucide-react";
import QRCode from "qrcode";
import "@fontsource/instrument-serif/latin-400.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "@fontsource-variable/dm-sans/wght.css";
import "./style.css";

const base = import.meta.env.BASE_URL;
const kinds = {
  voice: [AudioLines, "Voice conversation", "Conversation"],
  youtube: [Headphones, "Used YouTube with Sangi", "Music & video"],
  ride: [CarFront, "Opened Uber with Sangi", "Travel"],
  message: [ShieldCheck, "Checked a shared message", "Message safety"],
  call: [PhoneCall, "Screened an incoming call", "Call safety"],
};
const nav = ["Overview", "Family members", "Activity journal"];
const empty = { profile: null, members: [], events: [] };
function dayKey(d = new Date()) {
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
}
function bounds(day) {
  const d = new Date(day + "T00:00:00"),
    start = +d / 1000;
  d.setDate(d.getDate() + 1);
  return [start, +d / 1000];
}
function sample(day) {
  const members = [
    { id: "a", name: "Meera", relationship: "Mother", status: "connected" },
    { id: "b", name: "Arun", relationship: "Father", status: "connected" },
  ];
  const events =
    day === dayKey()
      ? [
          ["a", "youtube", 10, 42],
          ["b", "ride", 9, 15],
          ["a", "message", 8, 50],
          ["b", "voice", 8, 12],
        ].map(([member, kind, h, m]) => ({
          member,
          kind,
          at:
            +new Date(day + "T" + String(h).padStart(2, "0") + ":" + m) / 1000,
        }))
      : [];
  return { profile: { name: "Ananya", role: "Daughter" }, members, events };
}
const time = (at) =>
  new Date(at * 1000).toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
  });
const initial = (name) =>
  name
    .trim()
    .split(/\s+/)
    .map((s) => s[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
function Avatar({ m }) {
  return <span className="avatar initials">{initial(m.name)}</span>;
}
function Modal({ title, close, children }) {
  const ref = useRef(null);
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div className="modalhead">
        <h2>{title}</h2>
        <button aria-label="Close dialog" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
function PairCode({ m }) {
  const [qr, setQr] = useState("");
  useEffect(() => {
    let current = true;
    QRCode.toDataURL(m.code, { width: 220, margin: 3 }).then((url) => {
      if (current) setQr(url);
    });
    return () => {
      current = false;
    };
  }, [m.code]);
  return (
    <>
      <p>
        On {m.name}’s phone, open Sangi Settings, then Family sharing. Scan this
        code or type the letters and numbers below.
      </p>
      {qr && <img className="qr" src={qr} alt="Pairing QR code" />}
      <strong className="code">{m.code.match(/.{1,4}/g).join(" – ")}</strong>
      <p className="subtle">
        Waiting for {m.name} to confirm sharing on their phone.
      </p>
    </>
  );
}
function App() {
  const [page, setPage] = useState("Overview"),
    [day, setDay] = useState(dayKey()),
    [filter, setFilter] = useState("all"),
    [modal, setModal] = useState(""),
    [testCode, setTestCode] = useState("");
  const [user, setUser] = useState(null),
    [data, setData] = useState(empty),
    [configured, setConfigured] = useState(false),
    [authError, setAuthError] = useState(""),
    [error, setError] = useState(""),
    [loadError, setLoadError] = useState(""),
    [busy, setBusy] = useState(false),
    [challenge, setChallenge] = useState(null),
    [selected, setSelected] = useState(""),
    [tick, refreshJournal] = useState(0),
    [loaded, setLoaded] = useState(false);
  const sdk = useRef(null);
  useEffect(() => {
    import("./auth.js")
      .then(async (mod) => {
        sdk.current = mod;
        await mod.connect((u) => {
          setUser(u);
          setData(empty);
          setLoaded(false);
          setModal("");
          setFilter("all");
          setPage("Overview");
          setChallenge(null);
          setLoadError("");
        });
        setConfigured(true);
      })
      .catch(() =>
        setAuthError("Phone sign-in is unavailable on this preview server."),
      );
  }, []);
  useEffect(() => {
    if (!user) return;
    let active = true;
    const refresh = async () => {
      try {
        const [a, b] = bounds(day);
        const result = await sdk.current.api("?start=" + a + "&end=" + b);
        if (active) {
          setData(result);
          setLoaded(true);
          setLoadError("");
          if (!result.profile) setModal("profile");
        }
      } catch (e) {
        if (active) setLoadError(e.message);
      }
    };
    refresh();
    const timer = setInterval(refresh, 10000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user, day, tick]);
  const demo = !user,
    model = demo ? sample(day) : data;
  const { profile, members, events } = model;
  const visible = events.filter((e) => filter === "all" || e.member === filter),
    current = members.find((m) => m.id === selected);
  const open = (s) => {
      setError("");
      setModal(s);
    },
    go = (s) => {
      setPage(s);
      setFilter("all");
    };
  const add = () => open(demo ? "signin" : "add");
  const submit = (fn) => async (e) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await fn(Object.fromEntries(new FormData(e.target)));
    } catch (ex) {
      setError(
        ex.code?.startsWith("auth/")
          ? "Phone verification failed. Check your number or SMS code and try again."
          : ex.message,
      );
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    if (modal === "pair" && current?.status === "connected") setModal("paired");
  }, [modal, current?.status]);
  const setDate = (value) => {
    if (value && value <= dayKey()) {
      setDay(value);
      if (user) {
        setLoaded(false);
        setData((old) => ({ ...old, events: [] }));
      }
    }
  };
  const stepDay = (offset) => {
    const d = new Date(day + "T12:00");
    d.setDate(d.getDate() + offset);
    setDate(dayKey(d));
  };
  const dateControls = (
    <div className="dates">
      <button aria-label="Previous day" onClick={() => stepDay(-1)}>
        <ChevronLeft size={16} />
      </button>
      <label>
        <CalendarDays size={15} />
        {new Date(day + "T12:00").toLocaleDateString("en-IN", {
          day: "numeric",
          month: "short",
        })}
        <input
          aria-label="Journal date"
          type="date"
          max={dayKey()}
          value={day}
          onChange={(e) => setDate(e.target.value)}
        />
      </label>
      <button
        disabled={day >= dayKey()}
        aria-label="Next day"
        onClick={() => stepDay(1)}
      >
        <ChevronRight size={16} />
      </button>
    </div>
  );
  const memberList = (
    <div className="members">
      {members.map((m) => (
        <button
          key={m.id}
          className="member"
          onClick={() => {
            setSelected(m.id);
            if (m.status === "pending") open("pair");
            else {
              setPage("Activity journal");
              setFilter(m.id);
            }
          }}
        >
          <Avatar m={m} />
          <span>
            <b>{m.name}</b>
            <small>{m.relationship}</small>
          </span>
          <span className={"state " + m.status}>
            {m.status === "connected"
              ? "Connected"
              : m.status === "pending"
                ? "Pair device"
                : "Disconnected"}
          </span>
        </button>
      ))}
      {!members.length && (
        <p className="muted">
          Connect a family member’s Sangi app to see the moments they share.
        </p>
      )}
    </div>
  );
  const circle = (
    <section className="circle">
      <div className="circlehead">
        <Users size={21} strokeWidth={1.5} />
        <span>{String(members.length).padStart(2, "0")}</span>
      </div>
      <h2>Your family</h2>
      {memberList}
      <button className="add" onClick={add}>
        <Plus size={16} />
        Add family member
      </button>
    </section>
  );
  const journal = (
    <section className="journal">
      <div className="panelhead">
        <h2>{page === "Overview" ? "Activity journal" : "Shared activity"}</h2>
        {dateControls}
      </div>
      <div className="filters" aria-label="Filter activity by member">
        {[{ id: "all", name: "Everyone" }, ...members].map((m) => (
          <button
            key={m.id}
            aria-pressed={filter === m.id}
            onClick={() => setFilter(m.id)}
          >
            {m.name}
          </button>
        ))}
      </div>
      <div className="entries">
        {visible.slice(0, page === "Overview" ? 4 : undefined).map((e, i) => {
          const [Icon, title, category] = kinds[e.kind],
            m = members.find((x) => x.id === e.member);
          return (
            <div className="entry" key={i}>
              <time>{time(e.at)}</time>
              <span className={"eventicon " + e.kind}>
                <Icon size={18} strokeWidth={1.65} />
              </span>
              <div>
                <b>{title}</b>
                <small>
                  {m?.name} <span>·</span> {category}
                </small>
              </div>
            </div>
          );
        })}
        {!visible.length && (
          <p className="muted">No activity shared for this day.</p>
        )}
      </div>
      {page === "Overview" && visible.length > 4 && (
        <button className="textbtn" onClick={() => setPage("Activity journal")}>
          View all activity <ArrowRight size={15} />
        </button>
      )}
    </section>
  );
  return (
    <div className="shell">
      <header className="mast">
        <div className="mastin">
          <button
            aria-label="Sangi overview"
            className="brand"
            onClick={() => go("Overview")}
          >
            Sangi
            <span className="waves" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
          </button>
          <nav>
            {nav.map((s) => (
              <button
                key={s}
                aria-current={page === s ? "page" : undefined}
                onClick={() => go(s)}
              >
                {s === "Family members"
                  ? "Family"
                  : s === "Activity journal"
                    ? "Journal"
                    : s}
              </button>
            ))}
          </nav>
          <div className="accountnav">
            {demo ? (
              <button className="sign" onClick={() => open("signin")}>
                <UserRound size={16} />
                Sign in
              </button>
            ) : (
              <button className="sign" onClick={() => go("Settings")}>
                <UserRound size={16} />
                {profile?.name || "Account"}
              </button>
            )}
          </div>
        </div>
      </header>
      <main>
        {loadError && <p role="alert">{loadError}</p>}
        {page === "Overview" ? (
          <>
            <section className="hero">
              <img
                src={base + "radio-window.webp"}
                alt="A green parakeet perched on a blue Sangi radio beside a cup of tea"
              />
              <div className="herotext">
                <div className="heroDate">
                  {demo && <span className="sample">Sample journal</span>}
                  {new Date(day + "T12:00").toLocaleDateString("en-IN", {
                    weekday: "long",
                    day: "numeric",
                    month: "long",
                    year: "numeric",
                  })}
                </div>
                <h1>The family journal</h1>
                <p>
                  {members.length
                    ? "Shared moments from " +
                      new Intl.ListFormat("en").format(
                        members.slice(0, 3).map((m) => m.name),
                      ) +
                      (members.length > 3 ? " and family." : ".")
                    : "Connect your family to begin."}
                </p>
              </div>
            </section>
            <div className="grid">
              {journal}
              {circle}
            </div>
          </>
        ) : (
          <>
            <div className="inner">
              <h1>{page}</h1>
            </div>
            {page === "Family members" ? (
              circle
            ) : page === "Activity journal" ? (
              journal
            ) : (
              <section className="settings">
                <h2>Family account</h2>
                <p>
                  {profile?.name} · {profile?.role}
                </p>
                <button
                  className="outline"
                  onClick={() => open(demo ? "signin" : "profile")}
                >
                  Edit profile
                </button>
                {user && (
                  <button
                    className="outline"
                    onClick={() => sdk.current.logout()}
                  >
                    Sign out
                  </button>
                )}
              </section>
            )}
          </>
        )}
        <footer>
          <span>Sangi</span>
          {demo ? (
            <button onClick={() => open("signin")}>
              Sample family · Sign in for your journal{" "}
              <ArrowUpRight size={13} />
            </button>
          ) : (
            <small>
              <LockKeyhole size={13} />
              Private family journal
            </small>
          )}
        </footer>
        {!demo && !loaded && !loadError && (
          <p role="status">Loading your family journal…</p>
        )}
      </main>
      {modal && (
        <Modal
          title={
            {
              signin: "Welcome to Sangi",
              profile: "Your family profile",
              add: "Add a family member",
              pair: "Connect " + (current?.name || "a member"),
              paired: "Family member connected",
            }[modal]
          }
          close={() => {
            if (modal === "profile" && !profile) return;
            setModal("");
            setError("");
          }}
        >
          {modal === "signin" && (
            <form
              onSubmit={submit(async (v) => {
                if (challenge) await challenge.confirm(v.otp);
                else {
                  setChallenge(await sdk.current.send(v.phone));
                  if (import.meta.env.DEV)
                    setTestCode(await sdk.current.localCode(v.phone));
                }
              })}
            >
              <p>
                {challenge
                  ? "Enter the verification code we sent to your phone."
                  : "Use your phone number to open your private family journal."}
              </p>
              {challenge ? (
                <label>
                  SMS verification code
                  {testCode && <small>Local preview code · {testCode}</small>}
                  <input
                    name="otp"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    required
                    pattern="[0-9]{6}"
                  />
                </label>
              ) : (
                <label>
                  Phone number with country code
                  <input
                    type="tel"
                    autoComplete="tel"
                    name="phone"
                    placeholder="+919876543210"
                    required
                    pattern="[+][1-9][0-9]{6,14}"
                    title="Include country code and omit spaces"
                  />
                </label>
              )}
              <div id="captcha" />
              {authError && <p role="status">{authError}</p>}
              <button className="primary" disabled={!configured || busy}>
                {challenge ? "Verify code" : "Send SMS code"}
              </button>
              {challenge && (
                <button
                  type="button"
                  className="textbtn"
                  onClick={() => {
                    setChallenge(null);
                    setTestCode("");
                  }}
                >
                  Use another number
                </button>
              )}
            </form>
          )}
          {modal === "profile" && (
            <form
              onSubmit={submit(async (v) => {
                await sdk.current.api("/profile", "PUT", v);
                setData({ ...data, profile: v });
                setModal("");
                refreshJournal((t) => t + 1);
              })}
            >
              <label>
                Your name
                <input
                  name="name"
                  defaultValue={profile?.name}
                  maxLength="60"
                  required
                />
              </label>
              <label>
                Your family role
                <input
                  name="role"
                  defaultValue={profile?.role}
                  placeholder="Daughter, son, caregiver…"
                  maxLength="60"
                  required
                />
              </label>
              <button className="primary" disabled={busy}>
                Save profile
              </button>
            </form>
          )}
          {modal === "add" && (
            <form
              onSubmit={submit(async (v) => {
                const result = await sdk.current.api("/members", "POST", v);
                setData({
                  ...data,
                  members: [...members, { ...v, ...result, status: "pending" }],
                });
                setSelected(result.id);
                setModal("pair");
                refreshJournal((t) => t + 1);
              })}
            >
              <label>
                Family member’s name
                <input name="name" maxLength="60" required />
              </label>
              <label>
                Relationship to you
                <input
                  name="relationship"
                  placeholder="Mother, father, uncle…"
                  maxLength="60"
                  required
                />
              </label>
              <button className="primary" disabled={busy}>
                Create pairing code
              </button>
            </form>
          )}
          {modal === "pair" && current && <PairCode m={current} />}
          {modal === "paired" && (
            <p>
              {current?.name} has confirmed sharing. Their Sangi activity will
              appear in your journal.
            </p>
          )}
          {error && <p role="alert">{error}</p>}
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
