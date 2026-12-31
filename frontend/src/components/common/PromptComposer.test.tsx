import { useState } from 'react';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { COMPOSER_COPY } from '@/constants/composer';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { Attachment } from '@/types/attachments';
import { PromptComposer } from './PromptComposer';

const onSubmit = vi.fn();

function Harness({ initialAttachments = [] }: { initialAttachments?: Attachment[] }) {
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>(initialAttachments);
  return (
    <PromptComposer
      text={text}
      attachments={attachments}
      onTextChange={setText}
      onAddAttachment={(attachment) => setAttachments((current) => [...current, attachment])}
      onRemoveAttachment={(id) => setAttachments((current) => current.filter((item) => item.id !== id))}
      onSubmit={onSubmit}
    />
  );
}

const sendButton = () => screen.getByRole('button', { name: COMPOSER_COPY.send });
const fileInput = () => document.querySelector<HTMLInputElement>('input[type="file"]')!;

describe('PromptComposer', () => {
  beforeEach(() => onSubmit.mockReset());

  it('keeps send disabled until there is text or an attachment', async () => {
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    expect(sendButton()).toBeDisabled();

    await user.type(screen.getByRole('textbox'), 'A loyalty programme');
    expect(sendButton()).toBeEnabled();

    await user.click(sendButton());
    expect(onSubmit).toHaveBeenCalledOnce();
  });

  it('enables send for an attachment alone', () => {
    const notes: Attachment = { id: 'n', kind: 'notes', title: 'Kickoff', text: 'x' };
    renderWithProviders(<Harness initialAttachments={[notes]} />);
    expect(sendButton()).toBeEnabled();
  });

  it('adds accepted files as DOC chips and rejects other types with a message', async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderWithProviders(<Harness />);

    await user.upload(fileInput(), new File(['x'], 'PRD-rapid-cart.docx'));
    expect(await screen.findByText('PRD-rapid-cart.docx')).toBeInTheDocument();
    expect(screen.getByText('DOC')).toBeInTheDocument();

    await user.upload(fileInput(), new File(['x'], 'scope.xlsx'));
    expect(await screen.findByText('scope.xlsx')).toBeInTheDocument();

    await user.upload(fileInput(), new File(['x'], 'malware.exe'));
    expect(await screen.findByRole('alert')).toHaveTextContent(COMPOSER_COPY.unsupportedFiles('malware.exe'));
    expect(screen.queryByText('malware.exe')).not.toBeInTheDocument();
  });

  it('removes an attachment from its chip', async () => {
    const user = userEvent.setup();
    const notes: Attachment = { id: 'n', kind: 'notes', title: 'Kickoff call', text: 'x' };
    renderWithProviders(<Harness initialAttachments={[notes]} />);

    await user.click(screen.getByRole('button', { name: 'Remove Kickoff call' }));
    expect(screen.queryByText('Kickoff call')).not.toBeInTheDocument();
  });

  it('allows one repository: the menu item is disabled once one is attached', async () => {
    const user = userEvent.setup();
    renderWithProviders(<Harness />);

    await user.click(screen.getByRole('button', { name: new RegExp(COMPOSER_COPY.addButton) }));
    await user.click(screen.getByRole('menuitem', { name: /Add a repository/ }));
    await user.type(screen.getByLabelText('Repository link'), 'github.com/northwind/commerce-web');
    await user.click(screen.getByRole('button', { name: 'Add repository' }));
    expect(await screen.findByText('REPO')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: new RegExp(COMPOSER_COPY.addButton) }));
    const item = screen.getByRole('menuitem', { name: /Add a repository/ });
    expect(item).toHaveAttribute('aria-disabled', 'true');
    expect(item).toHaveTextContent(COMPOSER_COPY.menu.repositoryTaken);
  });

  it('adds meeting notes under their title, or "Meeting notes" without one', async () => {
    const user = userEvent.setup();
    renderWithProviders(<Harness />);

    await user.click(screen.getByRole('button', { name: new RegExp(COMPOSER_COPY.addButton) }));
    await user.click(screen.getByRole('menuitem', { name: /Paste meeting notes/ }));
    const add = screen.getByRole('button', { name: 'Add notes' });
    expect(add).toBeDisabled();

    await user.type(screen.getByLabelText('Notes'), 'Goal is fast discovery');
    await user.click(add);
    expect(await screen.findByText('Meeting notes')).toBeInTheDocument();
    expect(screen.getByText('NOTES')).toBeInTheDocument();
  });
});
