import type { ComponentProps } from 'react';
import type { ExtraProps } from 'react-markdown';

type Props = ComponentProps<'table'> & ExtraProps;

/** `table` override: a table wider than the document column scrolls sideways inside it. */
export function TableBlock({ node: _node, ...props }: Props) {
  return (
    <div className="overflow-x-auto">
      <table {...props} />
    </div>
  );
}
