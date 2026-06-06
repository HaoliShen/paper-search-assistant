import instance from "@/request/http";
import loginInstance from "@/request/http_login"

//一般情况下，接口类型会放到一个文件
// 下面两个TS接口，表示要传的参数
interface ReqLogin {
    username: string
    password: string
    is_superuser?: boolean
    admin_key?: string
}
interface ResLogin {
    access_token: string
    token_type?: string
}

interface ReqRegister {
    username: string
    email: string
    first_name: string
    last_name: string
    password: string
    is_superuser?: boolean
    admin_key?: string
}


// Res是返回的参数，T是泛型，需要自己定义，返回对数统一管理***
type Res<T> = Promise<ItypeAPI<T>>;
// 一般情况下响应数据返回的这三个参数，
// 但不排除后端返回其它的可能性，
interface ItypeAPI<T> {
    success: string | null // 返回状态码的信息，如请求成功等;
    result: T,//请求的数据，用泛型
    msg: string | null // 返回状态码的信息，如请求成功等
    message:string
    code: number //返回后端自定义的200，404，500这种状态码
    user: User
    users: User[]
    total_users: number
    total_pages: number
}

export interface User {
    username: string
    email: string
    first_name: string
    last_name: string
    is_active: boolean
    is_superuser: boolean
}

interface UserList {
    total: number
    users: User[]
}

interface LLMRequest {
    prompt: string
}

interface LLMResponse {
    response: string
}

export interface ChatMessage {
    role: 'user' | 'assistant'
    content: string
}

export interface Paper {
    id: number
    title: string
    authors: string
    source_filename: string
    document_type: string
    file_path: string
    source_url: string
    arxiv_id: string
    abstract: string
    keywords: string
    venue: string
    publish_year?: number | null
    metadata_text: string
    uploaded_at: string
}

export interface PaperChunk {
    id: number
    paper_id: number
    page: number
    chunk_index: number
    section_title: string
    section_path: string
    block_type: string
    content: string
}

export interface PaperDetail extends Paper {
    chunks: PaperChunk[]
}

export interface PaperList {
    total: number
    papers: Paper[]
}

export interface PaperSearchPassage {
    paper_id: number
    paper_title: string
    chunk_id: number
    page: number
    chunk_index: number
    section_title: string
    section_path: string
    block_type: string
    content: string
    score: number
}

export interface PaperRanking {
    paper_id: number
    paper_title: string
    score: number
    passage_count: number
    top_sections: string[]
}

export interface RerankStatus {
    enabled: boolean
    model: string
    provider: string
    reason: string
    candidate_count: number
}

export interface PaperSearchResponse {
    answer: string
    papers: Paper[]
    passages: PaperSearchPassage[]
    paper_rankings: PaperRanking[]
    rerank_status: RerankStatus
    used_model?: string
    provider?: string
}

//测试hello api
export const TestHello = (): Res<null> =>
    instance.get('/api/hello');

//登录 api
export const LoginApi = (data: ReqLogin): Promise<ResLogin> => {
    const body = new URLSearchParams()
    body.set('username', data.username)
    body.set('password', data.password)
    body.set('scope', `${data.is_superuser ? 'admin' : 'normal'} ${data.admin_key || ''}`.trim())
    return loginInstance.post('/api/token', body)
}

//注册 api
export const RegisterApi = (data: ReqRegister): Promise<User> =>
    instance.post('/api/users/', data);

//登出 api
export const LogoutApi = (): Res<null> =>
    instance.get('/api/logout');

//根据username查询用户信息api  get
export const GetUserInfoByUserName = (params: { userName: string }): Promise<User> =>
    instance.get(`/api/users/name/${params.userName}`);

export const GetUserInfoList = (params: { skip: number, limit: number }): Promise<UserList> =>
    instance.get(`/api/users/`, {params});

export const GetCurrentUser = (): Promise<User> =>
    instance.get(`/api/users/me/`);

export const UpdateUserStatus = (username: string, is_active: boolean): Promise<User> =>
    instance.patch(`/api/users/name/${username}/status`, {is_active});

export const DeleteUser = (username: string): Promise<{ message: string }> =>
    instance.delete(`/api/users/name/${username}`);

export const ChatWithLLM = (data: LLMRequest): Promise<LLMResponse> =>
    instance.post(`/api/chat`, data);

export const UploadPaper = (file: File): Promise<Paper> => {
    const formData = new FormData()
    formData.append('file', file)
    return instance.post(`/api/papers/upload`, formData, {
        headers: {'Content-Type': 'multipart/form-data'}
    })
}

export const ImportPaperUrl = (url: string): Promise<Paper> =>
    instance.post(`/api/papers/import-url`, {url});

export const GetPapers = (params: { skip?: number, limit?: number } = {}): Promise<PaperList> =>
    instance.get(`/api/papers`, {params});

export const GetPaperDetail = (paperId: number): Promise<PaperDetail> =>
    instance.get(`/api/papers/${paperId}`);

export const DeletePaper = (paperId: number): Promise<{ message: string, paper_id: number, total: number }> =>
    instance.delete(`/api/papers/${paperId}`);

export const SearchPapers = (data: {
    question: string,
    top_k: number,
    recommendation_top_k?: number,
    messages?: ChatMessage[],
    candidate_paper_ids?: number[],
    use_full_papers?: boolean,
}): Promise<PaperSearchResponse> =>
    instance.post(`/api/paper-search`, data);
