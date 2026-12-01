/** File: shell/tabs.ts
 *  What: the main navigation tabs per role, shared by the top bar (Header) and the phone bottom bar (BottomBar).
 *        teacher: Home, Board, Chat, Images, [Groups], Control · student: Home, Board, Evals, My model, Chat, [Group]
 *        validator: Home, Board, Chat, Data. "[...]" shows only when the selected challenge is in group mode.
 *  API data: none (the role, the selected slug and the challenge mode come from lib/session).
 */
import type { Role } from '../lib/api/types';

export interface Tab { id: string; href: string; icon: string; on: string[] }

export function navTabs(role: Role, slug: string, groupMode: boolean): Tab[] {
  const home: Tab = { id: 'home', href: '/', icon: 'house', on: ['home'] };
  const board: Tab = { id: 'board', href: `/c/${slug}/board`, icon: 'trophy', on: ['board'] };
  const chat: Tab = { id: 'chat', href: '/chat', icon: 'message-square', on: ['chat'] };
  if (role === 'teacher') {
    return [home, board, chat,
      { id: 'images', href: '/images', icon: 'images', on: ['images', 'data'] },
      ...(groupMode ? [{ id: 'groups', href: `/c/${slug}/groups`, icon: 'users', on: ['groups'] }] : []),
      { id: 'control', href: `/c/${slug}/control`, icon: 'settings', on: ['control', 'admin', 'newchallenge'] }];
  }
  if (role === 'validator') {
    return [home, board, chat, { id: 'validate', href: `/c/${slug}/validate`, icon: 'database', on: ['data'] }];
  }
  return [home, board,
    { id: 'evals', href: `/c/${slug}/evals`, icon: 'list-checks', on: ['evals', 'eval'] },
    { id: 'model', href: `/c/${slug}/model`, icon: 'git-commit-horizontal', on: ['model', 'check', 'kit'] },
    chat,
    ...(groupMode ? [{ id: 'group', href: `/c/${slug}/group`, icon: 'users', on: ['group'] }] : [])];
}
