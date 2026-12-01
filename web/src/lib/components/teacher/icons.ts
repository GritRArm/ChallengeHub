/** Extra Lucide icons for the teacher screens. Importing this file adds them to the shared icon table, so
 *  Icon.svelte and lib/icons.ts stay untouched. Only the icons listed here reach the bundle. */
import { icons, type IconNode } from '../../icons';
import Upload from 'lucide/dist/esm/icons/upload.mjs';
import Pencil from 'lucide/dist/esm/icons/pencil.mjs';
import MousePointer2 from 'lucide/dist/esm/icons/mouse-pointer-2.mjs';
import Redo2 from 'lucide/dist/esm/icons/redo-2.mjs';
import SquareDashed from 'lucide/dist/esm/icons/square-dashed.mjs';
import Tag from 'lucide/dist/esm/icons/tag.mjs';
import List from 'lucide/dist/esm/icons/list.mjs';
import KeyRound from 'lucide/dist/esm/icons/key-round.mjs';
import HeartPulse from 'lucide/dist/esm/icons/heart-pulse.mjs';
import Cpu from 'lucide/dist/esm/icons/cpu.mjs';
import HardDrive from 'lucide/dist/esm/icons/hard-drive.mjs';
import UserCheck from 'lucide/dist/esm/icons/user-check.mjs';
import UserX from 'lucide/dist/esm/icons/user-x.mjs';
import FileCode from 'lucide/dist/esm/icons/file-code.mjs';
import Keyboard from 'lucide/dist/esm/icons/keyboard.mjs';
import Move from 'lucide/dist/esm/icons/move.mjs';
import PackageOpen from 'lucide/dist/esm/icons/package-open.mjs';
import FileArchive from 'lucide/dist/esm/icons/file-archive.mjs';
import Link from 'lucide/dist/esm/icons/link.mjs';
import Unlink from 'lucide/dist/esm/icons/unlink.mjs';
import Wrench from 'lucide/dist/esm/icons/wrench.mjs';
import Gavel from 'lucide/dist/esm/icons/gavel.mjs';
import ClipboardList from 'lucide/dist/esm/icons/clipboard-list.mjs';
import CopyPlus from 'lucide/dist/esm/icons/copy-plus.mjs';
import UsersRound from 'lucide/dist/esm/icons/users-round.mjs';
import Split from 'lucide/dist/esm/icons/split.mjs';
import ArrowLeftRight from 'lucide/dist/esm/icons/arrow-left-right.mjs';
import ZoomOut from 'lucide/dist/esm/icons/zoom-out.mjs';
import ImagePlus from 'lucide/dist/esm/icons/image-plus.mjs';
import Files from 'lucide/dist/esm/icons/files.mjs';
import MessageCircle from 'lucide/dist/esm/icons/message-circle.mjs';
import Scale from 'lucide/dist/esm/icons/scale.mjs';
import RotateCw from 'lucide/dist/esm/icons/rotate-cw.mjs';
import Scissors from 'lucide/dist/esm/icons/scissors.mjs';
import Hand from 'lucide/dist/esm/icons/hand.mjs';
import Folder from 'lucide/dist/esm/icons/folder.mjs';
import FolderPlus from 'lucide/dist/esm/icons/folder-plus.mjs';

const extra: Record<string, unknown> = {
  upload: Upload, pencil: Pencil, 'mouse-pointer': MousePointer2, 'redo-2': Redo2, 'square-dashed': SquareDashed, tag: Tag,
  list: List, 'key-round': KeyRound, 'heart-pulse': HeartPulse, cpu: Cpu, 'hard-drive': HardDrive, 'user-check': UserCheck,
  'user-x': UserX, 'file-code': FileCode, keyboard: Keyboard, move: Move, 'package-open': PackageOpen, 'file-archive': FileArchive,
  link: Link, unlink: Unlink, wrench: Wrench, gavel: Gavel, 'clipboard-list': ClipboardList, 'copy-plus': CopyPlus,
  'users-round': UsersRound, split: Split, 'arrow-left-right': ArrowLeftRight, 'zoom-out': ZoomOut, 'image-plus': ImagePlus,
  files: Files, 'message-circle': MessageCircle, scale: Scale, 'rotate-cw': RotateCw, scissors: Scissors, hand: Hand, folder: Folder, 'folder-plus': FolderPlus,
};
for (const [k, v] of Object.entries(extra)) icons[k] ??= v as IconNode;
