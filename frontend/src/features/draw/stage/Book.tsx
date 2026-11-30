import { motion } from "motion/react";
import type { Winner } from "@/shared/api/types";
import { displayName } from "@/shared/lib/format";
import { Avatar } from "@/shared/ui";
import { clothOf, lettering, volume } from "./books";

const OUT = 0.7;
const TURN = 0.5;
export const OPEN_AT = 1.55;

interface Props {
  winner: Winner;
  total: number;
  title: string;
  shelf: number;
  /** Page size. */
  width: number;
  height: number;
  /** Wide screens show both pages. */
  spread: boolean;
  still: boolean;
}

/** The chosen book leaves the shelf spine first, turns its cover to the viewer and opens. */
export function Book({ winner, total, title, shelf, width, height, spread, still }: Props) {
  const name = displayName(winner);
  const onShelf = volume(name, shelf);
  const depth = Math.round((height * onShelf.width) / onShelf.height);
  const cloth = clothOf(name);
  const at = (delay: number, duration: number) => (still ? { duration: 0 } : { delay, duration, ease: [0.3, 0.1, 0.2, 1] as const });
  const size = name.length > 34 ? 0.074 : name.length > 22 ? 0.09 : 0.108;
  return (
    <div className="ds-space" style={{ width, height }}>
      <motion.div
        className="ds-book"
        initial={still ? false : { rotateY: 90, scale: onShelf.height / height, x: 0, y: (shelf - onShelf.height) / 2 }}
        animate={{ rotateY: 0, scale: 1, x: spread ? width / 2 : 0, y: 0 }}
        transition={{ scale: at(0, OUT), y: at(0, OUT), rotateY: at(TURN, 0.95), x: at(OPEN_AT, 1.1) }}
      >
        <div className="ds-back-cover" style={{ background: cloth, transform: `translateZ(${-depth}px)` }} />
        <div className="ds-edge" style={{ width: depth, transform: `rotateY(90deg)` }} />
        <div className="ds-spine ds-spine-3d" data-bands={onShelf.bands} style={{ width: depth, left: -depth, background: cloth, fontSize: lettering({ name, width: depth, height }) }}>
          <span>{name}</span>
        </div>
        <div className="ds-page">
          {!spread && <p className="ds-page-place">{total > 1 ? `${winner.position}-g'olib` : "G'olib"}</p>}
          <Avatar src={winner.avatar_url} name={name} size={Math.round(width * 0.4)} className="ds-portrait" />
          <p className="ds-name" style={{ fontSize: width * size }}>{name}</p>
          {winner.username && <p className="ds-user">@{winner.username}</p>}
          {winner.valid_referrals > 0 && <p className="ds-fact"><b>{winner.valid_referrals}</b> ta do'st taklif qilgan</p>}
        </div>
        <motion.div className="ds-cover" initial={still ? false : { rotateY: 0 }} animate={{ rotateY: -180 }} transition={at(OPEN_AT, 1.1)}>
          <div className="ds-face ds-front" style={{ background: cloth }}>
            <div className="ds-frame"><span>{title}</span></div>
          </div>
          <div className="ds-face ds-inside" style={{ background: cloth }}>
            <div className="ds-endpaper">
              <div className="ds-plate">
                {total > 1 ? <><b>{winner.position}</b><span>g'olib</span></> : <span>G'olib</span>}
                <small>{title}</small>
              </div>
            </div>
          </div>
        </motion.div>
      </motion.div>
    </div>
  );
}
