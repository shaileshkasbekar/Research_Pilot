import { ArrowLeft, Compass } from "lucide-react";
import { Link } from "react-router-dom";
import Background from "../components/Background";

export default function NotFoundPage() {
  return (
    <div className="relative isolate -mt-16 flex min-h-screen items-center justify-center overflow-hidden px-4 text-center">
      <Background />
      <div className="animate-fade-up">
        <span className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-surface text-indigo-600 shadow-xl">
          <Compass className="h-8 w-8" />
        </span>
        <p className="mt-6 font-display text-7xl font-extrabold text-gradient">404</p>
        <h1 className="mt-2 text-2xl font-bold">This page went off the map</h1>
        <p className="mt-2 text-slate-500">The page you're looking for doesn't exist or was moved.</p>
        <Link to="/" className="btn-primary mt-8">
          <ArrowLeft className="h-4 w-4" /> Back home
        </Link>
      </div>
    </div>
  );
}
