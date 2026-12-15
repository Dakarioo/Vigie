import { useEffect, useState } from "react";

import { useRecorded } from "../api/demo/recorded";
import { isRecorded } from "../app/space";

/** Current time, refreshed at a slow pace: it only serves to write elapsed times. */
function useClock(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 10_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

/** A recorded situation does not age. */
const useRecordedNow = () => new Date(useRecorded().state.now);

export const useNow = isRecorded ? useRecordedNow : useClock;
