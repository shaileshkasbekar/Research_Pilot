/** Soft animated "aurora" gradient blobs + dot grid used behind hero sections. */
export default function Background({ className = "" }) {
  return (
    <div aria-hidden className={`pointer-events-none absolute inset-0 -z-10 overflow-hidden ${className}`}>
      <div className="bg-dots absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_75%)]" />
      <div className="absolute -top-40 left-1/2 h-[34rem] w-[34rem] -translate-x-[85%] animate-float rounded-full bg-indigo-400/25 blur-3xl" />
      <div className="absolute -top-24 left-1/2 h-[30rem] w-[30rem] translate-x-[5%] animate-float-slow rounded-full bg-fuchsia-400/20 blur-3xl" />
      <div className="absolute top-40 left-1/2 h-[22rem] w-[22rem] -translate-x-1/2 animate-float rounded-full bg-violet-400/20 blur-3xl" />
    </div>
  );
}
