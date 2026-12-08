import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { REPO_DIALOG_COPY } from '@/constants/composer';
import { AddRepositoryDialog } from './AddRepositoryDialog';

const onAdd = vi.fn();
const onOpenChange = vi.fn();

function renderDialog() {
  render(<AddRepositoryDialog open onOpenChange={onOpenChange} onAdd={onAdd} />);
  return userEvent.setup();
}

const submit = () => screen.getByRole('button', { name: REPO_DIALOG_COPY.submit });

describe('AddRepositoryDialog', () => {
  beforeEach(() => {
    onAdd.mockReset();
    onOpenChange.mockReset();
  });

  it('shows no error until the first attempt, then explains an invalid link', async () => {
    const user = renderDialog();
    await user.type(screen.getByLabelText('Repository link'), 'https://github.com');
    expect(screen.queryByText(REPO_DIALOG_COPY.invalidLink)).not.toBeInTheDocument();

    await user.click(submit());
    expect(screen.getByText(REPO_DIALOG_COPY.invalidLink)).toBeInTheDocument();
    expect(onAdd).not.toHaveBeenCalled();
  });

  it('asks a private repository for a token', async () => {
    const user = renderDialog();
    await user.type(screen.getByLabelText('Repository link'), 'github.com/acme/api');
    await user.click(screen.getByRole('radio', { name: /Private/ }));
    await user.click(submit());
    expect(screen.getByText(REPO_DIALOG_COPY.missingToken)).toBeInTheDocument();

    await user.type(screen.getByLabelText('Access token'), 'ghp_secret');
    await user.click(submit());
    expect(onAdd).toHaveBeenCalledWith({
      url: 'https://github.com/acme/api',
      name: 'api',
      branch: undefined,
      token: 'ghp_secret',
    });
  });

  it('sends the trimmed branch and no token for a public repository', async () => {
    const user = renderDialog();
    await user.type(screen.getByLabelText('Repository link'), 'github.com/northwind/commerce-web');
    await user.type(screen.getByLabelText('Branch'), ' release/2.4 ');
    await user.click(submit());

    expect(onAdd).toHaveBeenCalledWith({
      url: 'https://github.com/northwind/commerce-web',
      name: 'commerce-web',
      branch: 'release/2.4',
      token: undefined,
    });
  });
});
