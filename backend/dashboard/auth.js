import { initializeApp } from "firebase/app";
import {
  connectAuthEmulator,
  getAuth,
  onAuthStateChanged,
  RecaptchaVerifier,
  signInWithPhoneNumber,
  signOut,
} from "firebase/auth";

let auth;

export async function connect(listener) {
  const response = await fetch("/v1/family/config");
  if (!response.ok)
    throw Error("Phone sign-in is unavailable on this preview.");
  const config = await response.json();
  if (!config.apiKey)
    throw Error("Phone sign-in has not been configured on this server.");
  auth = getAuth(initializeApp(config));
  if (
    import.meta.env.DEV &&
    import.meta.env.VITE_FAMILY_TEST_AUTH === "1" &&
    config.localEmulator &&
    location.hostname === "127.0.0.1"
  ) {
    connectAuthEmulator(auth, "http://127.0.0.1:19199", {
      disableWarnings: true,
    });
  }
  onAuthStateChanged(auth, listener);
}
export async function signInRoute(phone) {
  const response = await fetch("/v1/family/signin-route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone }),
    cache: "no-store",
  });
  if (response.ok) {
    const { next } = await response.json();
    if (next === "sign-in" || next === "sign-up") return next;
  }
  throw Error("Couldn’t check your registration. Please try again.");
}

let verifier;
export async function send(phone) {
  verifier?.clear();
  verifier = new RecaptchaVerifier(auth, "captcha", { size: "invisible" });
  return signInWithPhoneNumber(auth, phone, verifier);
}
export const logout = () => signOut(auth);
export async function api(path, method = "GET", data) {
  const token = await auth.currentUser.getIdToken();
  const response = await fetch("/v1/family" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: data ? JSON.stringify(data) : undefined,
    cache: "no-store",
  });
  if (!response.ok)
    throw Error("Couldn’t save or load your family journal. Please try again.");
  return response.json();
}
