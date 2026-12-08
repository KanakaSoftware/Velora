import { Skeleton } from '@/components/ui/skeleton';

interface Props {
  count: number;
  /** Classes for each row, e.g. its height. */
  rowClassName: string;
}

/** `count` placeholder rows for a list that is loading. */
export function SkeletonRows({ count, rowClassName }: Props) {
  return Array.from({ length: count }, (_, index) => <Skeleton key={index} className={rowClassName} />);
}
