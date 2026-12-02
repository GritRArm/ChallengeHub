/** File: shell/tabs.ts
 *  What: the main navigation tabs per role, shared by the top bar (Header) and the phone bottom bar (BottomBar).
 *        teacher: Home, Board, Chat, Images, [Groups], Control · student: Home, Board, Evals, My model, Chat, [Group]
 *        validator: Home, Board, Chat, Data. "[...]" shows only when the selected challenge is in group mode.
 *        With no challenge yet (fresh install) the challenge tabs open the challenge list, Control the new-challenge wizard.
 *  API data: none (the role, the selected slug and the challenge mode come from lib/session).
 */
import type { Role } from '../lib/api/types';
import { chPath } from '../lib/paths';

export interface Tab { id: string; href: string; icon: string; on: string[] }

export function navTabs(role: Role, slug: string, groupMode: boolean): Tab[] {
  const home: Tab = { id: 'home', href: '/', icon: 'house', on: ['home'] };
  const board: Tab = { id: 'board', href: chPath(slug, '/board'), icon: 'trophy', on: ['board'] };
  const chat: Tab = { id: 'chat', href: '/chat', icon: 'message-square', on: ['chat'] };
  if (role === 'teacher') {
    return [home, board, chat,
      { id: 'images', href: '/images', icon: 'images', on: ['images', 'data'] },
      ...(groupMode ? [{ id: 'groups', href: chPath(slug, '/groups'), icon: 'users', on: ['groups'] }] : []),
      { id: 'control', href: chPath(slug, '/control', '/challenges/new'), icon: 'settings', on: ['control', 'admin', 'newchallenge'] }];
  }
  if (role === 'validator') {
    return [home, board, chat, { id: 'validate', href: chPath(slug, '/validate'), icon: 'database', on: ['data'] }];
  }
  return [home, board,
    { id: 'evals', href: chPath(slug, '/evals'), icon: 'list-checks', on: ['evals', 'eval'] },
    { id: 'model', href: chPath(slug, '/model'), icon: 'git-commit-horizontal', on: ['model', 'check', 'kit'] },
    chat,
    ...(groupMode ? [{ id: 'group', href: chPath(slug, '/group'), icon: 'users', on: ['group'] }] : [])];
}
