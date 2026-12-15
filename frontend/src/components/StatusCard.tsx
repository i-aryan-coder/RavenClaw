interface StatusCardProps {
  title: string;
  value: string;
  tone?: "neutral" | "success" | "warning";
}

export function StatusCard({ title, value, tone = "neutral" }: StatusCardProps) {
  return (
    <section className={`status-card status-card--${tone}`}>
      <span>{title}</span>
      <strong>{value}</strong>
    </section>
  );
}

