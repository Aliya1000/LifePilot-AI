interface SectionHeaderProps {
  badge: string;
  title: string;
  highlight?: string;
  subtitle: string;
  align?: "center" | "left";
}

/**
 * Consistent futuristic section header with pill badge, display title, and subtitle.
 */
export default function SectionHeader({
  badge,
  title,
  highlight,
  subtitle,
  align = "center",
}: SectionHeaderProps) {
  const alignment =
    align === "center" ? "mx-auto text-center items-center" : "text-left items-start";

  return (
    <div className={`flex max-w-3xl flex-col ${alignment}`}>
      <span className="inline-flex items-center gap-2 rounded-full border border-blue-400/25 bg-blue-500/10 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-blue-300">
        <span className="h-1.5 w-1.5 rounded-full bg-purple-400 shadow-[0_0_8px_#a855f7]" />
        {badge}
      </span>
      <h2 className="mt-4 text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-[2.65rem] lg:leading-tight">
        {title}{" "}
        {highlight ? (
          <span className="bg-gradient-to-r from-blue-400 via-sky-300 to-purple-400 bg-clip-text text-transparent">
            {highlight}
          </span>
        ) : null}
      </h2>
      <p className="mt-4 text-base leading-relaxed text-slate-400 sm:text-lg">
        {subtitle}
      </p>
    </div>
  );
}
