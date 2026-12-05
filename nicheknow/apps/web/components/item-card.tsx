import Link from "next/link";
import { categoryBySlug, campusName, daysUntil, formatDateTime, isPast, type Item } from "@nicheknow/shared";
import { highlight } from "@/components/highlight";
import { FavoriteButton } from "@/components/favorite-button";

interface Props {
  item: Item;
  query?: string;
}

export function ItemCard({ item, query }: Props) {
  const cat = categoryBySlug(item.category);
  const when = item.startsAt ? formatDateTime(item.startsAt) : formatDateTime(item.publishedAt);
  const ended = isPast(item.startsAt);
  const days = daysUntil(item.startsAt);
  // 只在“一周内”“还没结束”时提醒：更远的写“23 天后”没有行动价值
  const soon = ended ? null : days !== null && days <= 7 ? days : null;

  return (
    <li className="item-card">
      <div className="badges">
        <span className="badge badge-cat">{cat?.name ?? item.category}</span>
        {item.needSignup && <span className="badge badge-signup">需报名</span>}
        {item.isOfficial && <span className="badge badge-official">官方来源</span>}
        <span className="badge badge-campus">{campusName(item.campus)}</span>
        {ended && <span className="badge badge-ended">已结束</span>}
        {soon !== null && (
          <span className="badge badge-soon">{soon === 0 ? "就在今天" : `${soon} 天后`}</span>
        )}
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
        <span className="card-fav">
          <FavoriteButton item={item} compact />
        </span>
      </div>
    </li>
  );
}
