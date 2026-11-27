import WinnerSelection from "../components/WinnerSelection";
import { PageHeader } from "../components/ui";
import { useContest } from "../context/app";
import { NeedContest } from "./Dashboard";

export default function Winners() {
  const { contest } = useContest();
  if (!contest) return <NeedContest />;
  return (
    <>
      <PageHeader title="G'olib aniqlash" subtitle="Faqat g'oliblikka da'vogar ishtirokchilar orasidan, server tomonida tasodifiy tanlanadi" />
      <WinnerSelection contestId={contest.id} />
    </>
  );
}
