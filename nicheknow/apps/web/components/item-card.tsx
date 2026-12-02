import Link from "next/link";
import { categoryBySlug, campusName, formatDateTime, type Item } from "@nicheknow/shared";
import { highlight } from "@/components/highlight";

interface Props {
  item: Item;
  query?: string;
}

export function ItemCard({ item, query }: Props) {
  const cat = categoryBySlug(item.category);
  const when = item.startsAt ? formatDateTime(item.startsAt) : formatDateTime(item.publishedAt);

  return (
    <li className="item-card">
      <div className="badges">
        <span className="badge badge-cat">{cat?.name ?? item.category}</span>
        {item.needSignup && <span className="badge badge-signup">需报名</span>}
        {item.isOfficial && <span className="badge badge-official">官方来源</span>}
        <span className="badge badge-campus">{campusName(item.campus)}</span>
      </div>

      <h3 className="item-title">
        <Link href={`/item/${item.id}`}>{highlight(item.title, query)}</Link>
      </h3>

      <p className="item-summary">{highlight(item.summary, query)}</p>

      <div className="meta">
        <span>{when}</span>
        <span className="dot-sep">{item.venue}</span>
        <span className="dot-sep">{item.organizer}</span>
        <span className="dot-sep">来源：{item.sourceName}</span>
      </div>
    </li>
  );
}
