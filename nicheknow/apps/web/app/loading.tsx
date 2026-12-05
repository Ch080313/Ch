export default function Loading() {
  return (
    <div className="container page">
      <div className="skeleton-page" aria-busy="true" aria-live="polite">
        <span className="skeleton skeleton-kicker" />
        <span className="skeleton skeleton-title" />
        <span className="skeleton skeleton-lede" />
        <div className="skeleton-bar">
          <span className="skeleton skeleton-chip" />
          <span className="skeleton skeleton-chip" />
          <span className="skeleton skeleton-chip" />
        </div>
        <ul className="skeleton-list">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <li key={i} className="skeleton-card">
              <span className="skeleton skeleton-badge" />
              <span className="skeleton skeleton-line" />
              <span className="skeleton skeleton-line short" />
            </li>
          ))}
        </ul>
        <span className="skeleton-note">正在取最近的校园信息…</span>
      </div>
    </div>
  );
}
