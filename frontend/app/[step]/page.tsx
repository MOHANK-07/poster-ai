import Settings from "../components/settings";
import { notFound } from "next/navigation";
import Auth from "./auth";

const titles = {
  register: "Create your account",
  "verify-email": "Verify your email",
  login: "Welcome back",
  "forgot-password": "Forgot password?",
  "verify-otp": "Check your inbox",
  "reset-password": "Set a new password",
  account: "Settings",
};
export type Step = keyof typeof titles;
type Props = { params: Promise<{ step: string }> };
export function generateStaticParams() {
  return Object.keys(titles).map((step) => ({ step }));
}
export const dynamicParams = false;

async function stepName({ params }: Props) {
  const { step } = await params;
  if (!Object.hasOwn(titles, step)) notFound();
  return step as Step;
}
export async function generateMetadata(props: Props) {
  return { title: titles[await stepName(props)] + " · PosterAI" };
}
export default async function Page(props: Props) {
  const step = await stepName(props);
  if(step==="account") return <Settings/>
  return <Auth key={step} step={step} title={titles[step]} />;
}
