"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { resetSession } from "../components/session";
import Identity from "../components/identity";
import { ArrowRight, Eye, EyeOff, LoaderCircle } from "lucide-react";
import type { Step } from "./page";
import { request, ApiError } from "./api";
import "./auth.css";

const fields = {
  register: ["username", "email", "password", "confirm_password"],
  login: ["identifier", "password"],
  "forgot-password": ["email"],
  "verify-email": ["email", "otp"],
  "verify-otp": ["email", "otp"],
  "reset-password": ["password", "confirm_password"],
  account: [],
} as const;
const labels = {
  email: "Email address",
  username: "Username",
  identifier: "Email or username",
  password: "Password",
  confirm_password: "Confirm password",
  otp: "6-digit code",
};
const actions = {
  login: "Sign in",
  register: "Create account",
  "forgot-password": "Send reset code",
  "verify-email": "Verify email",
  "verify-otp": "Verify code",
  "reset-password": "Update password",
  account: "Sign out",
};
const hints = {
  login: "Sign in to your PosterAI account.",
  register: "Get started with your email and a password.",
  "forgot-password": "Enter your email to request a password reset code.",
  "verify-email": "Enter the code from your email. It expires in 5 minutes.",
  "verify-otp":
    "If your account is eligible, you’ll receive a code by email. It expires in 5 minutes.",
  "reset-password":
    "Choose a strong password. This will sign you out on all devices.",
  account: "",
};
type Field = keyof typeof labels;
const email = z
  .string()
  .trim()
  .max(254)
  .email("Enter a valid email address.")
  .regex(/^[\x00-\x7F]+$/, "Use an ASCII email address.");
const password = z
  .string()
  .min(12, "Use at least 12 characters.")
  .max(128)
  .regex(
    /^(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])/,
    "Include uppercase and lowercase letters and a number.",
  );
const passwords = {
  password,
  confirm_password: z.string().min(1, "Confirm your password."),
};
const challenge = z.object({
  email,
  otp: z.string().regex(/^\d{6}$/, "Enter all six digits."),
});
const match = ({
  password,
  confirm_password,
}: z.infer<ReturnType<typeof passwordSchema>>) => password === confirm_password;
function passwordSchema() {
  return z.object(passwords);
}
const mismatch = {
  message: "Passwords don’t match.",
  path: ["confirm_password"],
};
const schemas = {
  register: z
    .object({
      ...passwords,
      email,
      username: z
        .string()
        .trim()
        .regex(
          /^[A-Za-z][A-Za-z0-9_]{2,31}$/,
          "Use 3–32 letters, numbers or underscores. Start with a letter.",
        ),
    })
    .refine(match, mismatch),
  login: z.object({
    identifier: z
      .string()
      .trim()
      .min(1, "Enter your email or username.")
      .max(254),
    password: z.string().min(1, "Enter your password.").max(128),
  }),
  "forgot-password": z.object({ email }),
  "verify-email": challenge,
  "verify-otp": challenge,
  "reset-password": passwordSchema().refine(match, mismatch),
  account: z.object({}),
};

export default function Auth({ step, title }: { step: Step; title: string }) {
  const router = useRouter();
  const [error, setError] = useState<ApiError>();
  const [notice, setNotice] = useState("");
  const [shown, setShown] = useState<Partial<Record<Field, boolean>>>({});
  const [identity, setIdentity] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const verify = step === "verify-otp" || step === "verify-email";
  const {
    register,
    setValue,
    getValues,
    trigger,
    handleSubmit,
    formState: { errors },
  } = useForm<Record<string, string>>({
    resolver: zodResolver(
      schemas[step] as z.ZodType<
        Record<string, string>,
        Record<string, string>
      >,
    ),
  });

  useEffect(() => {
    if (verify) {
      setValue("email", sessionStorage.getItem(step) || "");
      setRemaining(
        Math.max(
          0,
          Math.ceil(
            (Number(sessionStorage.getItem(step + "-until")) - Date.now()) /
              1000,
          ),
        ),
      );
    }
    const flash = sessionStorage.getItem("notice");
    if (flash) {
      setNotice(flash);
      sessionStorage.removeItem("notice");
    }
    if (step === "account") {
      request("me")
        .then((data) => setIdentity(data.username))
        .catch(setError);
    }
  }, [step, verify, setValue]);

  useEffect(() => {
    if (!remaining) return;
    const timer = setTimeout(() => setRemaining(remaining - 1), 1000);
    return () => clearTimeout(timer);
  }, [remaining]);

  function go(next: Step, message = "") {
    if (message) sessionStorage.setItem("notice", message);
    router.replace("/" + next);
  }
  async function run(data: Record<string, string>, resend = false) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(undefined);
    setNotice("");
    try {
      if (resend) {
        const result = await request(
          step === "verify-email" ? "resend-verification" : "forgot-password",
          { email: data.email.trim() },
        );
        setNotice(result.message);
        setRemaining(60);
        sessionStorage.setItem(step + "-until", String(Date.now() + 60000));
        setValue("otp", "");
        locked.current = false;
        setBusy(false);
        return;
      }
      const result = await request(step === "account" ? "logout" : step, data);
      if (step === "login") {
        resetSession(true);
        const current = await request("me");
        if (
          current.email !== result.email ||
          current.username !== result.username
        )
          throw new ApiError(
            "Your account changed. Sign in again.",
            "session_changed",
          );
        window.location.replace("/dashboard");
        return;
      }
      if (
        step === "register" ||
        step === "reset-password" ||
        step === "account"
      )
        resetSession(false);
      if (verify) sessionStorage.removeItem(step);
      if (step === "register" || step === "forgot-password") {
        const next = step === "register" ? "verify-email" : "verify-otp";
        sessionStorage.setItem(next, data.email);
        sessionStorage.setItem(next + "-until", String(Date.now() + 60000));
        if (step === "register") window.location.replace("/verify-email");
        else go(next);
      } else if (step === "verify-otp") go("reset-password", "Code verified.");
      else if (step === "reset-password" || step === "account") {
        sessionStorage.setItem("notice", result.message);
        window.location.replace("/login");
      } else go("login", result.message);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e
          : new ApiError("Please try again.", "unknown"),
      );
      locked.current = false;
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <section className="entry">
        <Link className="brand" href="/">
          <Identity />
        </Link>
        <div className="sheet">
          <h1>{title}</h1>
          <p>
            {step === "account"
              ? identity
                ? "Signed in as " + identity
                : error
                  ? ""
                  : "Checking your session…"
              : hints[step]}
          </p>
          <form
            method="post"
            noValidate
            onSubmit={handleSubmit((data) => run(data))}
          >
            {fields[step].map((name) => {
              const secret = name === "password" || name === "confirm_password";
              return (
                <div key={name}>
                  <div className="label">
                    <label htmlFor={name}>
                      {step === "reset-password" && name === "password"
                        ? "New password"
                        : labels[name]}
                    </label>
                    {step === "login" && secret && (
                      <Link href="/forgot-password">Forgot password?</Link>
                    )}
                  </div>
                  <div className="control">
                    <input
                      {...register(name)}
                      id={name}
                      disabled={busy}
                      type={
                        secret && !shown[name]
                          ? "password"
                          : name === "email"
                            ? "email"
                            : "text"
                      }
                      autoCapitalize="none"
                      inputMode={name === "otp" ? "numeric" : undefined}
                      autoComplete={
                        name === "otp"
                          ? "one-time-code"
                          : secret
                            ? step === "login"
                              ? "current-password"
                              : "new-password"
                            : name === "email"
                              ? "email"
                              : "username"
                      }
                      maxLength={
                        name === "otp"
                          ? 6
                          : secret
                            ? 128
                            : name === "username"
                              ? 32
                              : 254
                      }
                      aria-invalid={!!errors[name]}
                      aria-describedby={name + "-info"}
                    />
                    {secret && (
                      <button
                        type="button"
                        className="eye"
                        aria-label={
                          (shown[name] ? "Hide " : "Show ") +
                          labels[name].toLowerCase()
                        }
                        onClick={() =>
                          setShown({ ...shown, [name]: !shown[name] })
                        }
                      >
                        {shown[name] ? <EyeOff size={19} /> : <Eye size={19} />}
                      </button>
                    )}
                  </div>
                  <div id={name + "-info"}>
                    {errors[name] ? (
                      <small role="alert">{errors[name]?.message}</small>
                    ) : name === "password" && step !== "login" ? (
                      <small>
                        12+ characters with uppercase, lowercase and a number.
                      </small>
                    ) : null}
                  </div>
                </div>
              );
            })}
            {notice && (
              <p className="notice" role="status">
                {notice}
              </p>
            )}
            {error && (
              <div className="problem" role="alert">
                {error.message}{" "}
                {["unverified", "duplicate_identity"].includes(error.code) && (
                  <Link href="/verify-email">Verify email</Link>
                )}
                {step === "reset-password" && (
                  <Link href="/forgot-password"> Request a new code</Link>
                )}
              </div>
            )}
            {(step !== "account" || identity) && (
              <button className="primary" disabled={busy} type="submit">
                {busy ? (
                  <>
                    <LoaderCircle className="animate-spin" size={19} />
                    Please wait…
                  </>
                ) : (
                  <>
                    {actions[step]}
                    <ArrowRight size={18} />
                  </>
                )}
              </button>
            )}
          </form>
          {verify && (
            <button
              className="resend"
              disabled={busy || remaining > 0}
              onClick={async () => {
                if (await trigger("email")) await run(getValues(), true);
              }}
            >
              {remaining ? "Resend code in " + remaining + "s" : "Resend code"}
            </button>
          )}
          <footer>
            {step === "login" ? (
              <>
                New to PosterAI? <Link href="/register">Create an account</Link>
              </>
            ) : step === "account" && identity ? (
              <Link href="/dashboard">My businesses</Link>
            ) : (
              <>
                {step === "register" ? "Already have an account? " : ""}
                <Link href="/login">
                  {step === "register" ? "Sign in" : "Back to sign in"}
                </Link>
              </>
            )}
          </footer>
        </div>
      </section>
      <aside aria-hidden="true">
        <div className="print">
          <div className="art-title">
            Solar
            <br />
            Bloom
          </div>
          <svg viewBox="0 0 400 410" fill="none">
            <circle cx="200" cy="190" r="156" fill="#ff6939" />
            {Array.from({ length: 16 }, (_, i) => (
              <ellipse
                key={i}
                cx="200"
                cy="118"
                rx="33"
                ry="80"
                fill="#30216b"
                transform={`rotate(${i * 22.5} 200 215)`}
              />
            ))}
            <circle cx="200" cy="215" r="67" fill="#f9f4d5" />
            <circle cx="200" cy="215" r="46" fill="#ff6939" />
            <path
              fill="#30216b"
              d="M200 174Q202 214 241 215Q202 217 200 256Q198 217 159 215Q198 214 200 174"
            />
          </svg>
          <div className="caption">
            <span>POSTERAI</span>
            <span>ART SERIES &nbsp; / &nbsp; 01</span>
          </div>
        </div>
      </aside>
    </main>
  );
}
