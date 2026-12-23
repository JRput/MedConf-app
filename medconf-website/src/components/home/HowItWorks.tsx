// src/components/home/HowItWorks.tsx
//
// "How it works" (mockup E): four stops on one route line, FIND -> TRACK -> LOG -> CONNECT. CONNECT is MediConnect,
// coming soon (dashed segment, "Coming soon", its rules in small print). On desktop the line drives one demo
// panel on a sticky stage (HowStage + HowDemo); on phones, tablets and without scripts each stop is followed
// by its own still frame (HowFrames). Each shows the real feature with the real wording; the events in them are
// invented and labelled "Illustration". Server component; HowStage is the island.

import { Reveal } from '@/components/motion/Reveal'
import { HOW_STOPS } from '@/lib/home/how'
import { ConnectFrame, FindFrame, LogFrame, TrackFrame } from './HowFrames'
import { HowStage } from './HowStage'
import s from './home.module.css'
import h from './how.module.css'

export function HowItWorks({ eventCount, societyCount }: { eventCount: number; societyCount: number }) {
  return (
    <section id="how" className={`${s.sec} ${h.how}`} aria-labelledby="how-h">
      <div className={s.wrap}>
        <div className={h.head}>
          <Reveal as="h2" id="how-h" className={`${s.poster} ${s.h2}`}>
            How it <span className={s.acc}>works</span>
          </Reveal>
          <Reveal as="p" className={s.lede}>
            Four stops: find, track, log, connect.
          </Reveal>
        </div>
        <HowStage
          stops={HOW_STOPS}
          eventCount={eventCount}
          societyCount={societyCount}
          frames={[<FindFrame key="find" />, <TrackFrame key="track" />, <LogFrame key="log" />, <ConnectFrame key="connect" />]}
        />
      </div>
    </section>
  )
}
